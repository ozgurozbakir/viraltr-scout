from pathlib import Path

from viraltr_scout.models import GateDecision, Source, Track, VideoCandidate
from viraltr_scout.storage.sqlite import SQLiteStore
from viraltr_scout.studio.cli import _build_analyzer
from viraltr_scout.studio.eligibility import (
    StudioRoute,
    candidate_studio_eligibility,
    trend_studio_eligibility,
)
from viraltr_scout.studio.models import (
    Highlight,
    SceneSegment,
    StudioStatus,
    TranscriptSegment,
    TurkishUnderstanding,
)
from viraltr_scout.studio.providers import TranscriptResult, UnderstandingResult
from viraltr_scout.studio.runner import StudioRunner
from viraltr_scout.trends.base import ReuseRoute, TrendSignal


def _candidate() -> VideoCandidate:
    item = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="abc",
        title="Mehrsprachiges Beispiel",
        source_url="https://example.test/video",
        author="Creator",
        license_name="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
    )
    item.license_decision = GateDecision.PASS
    item.rights_decision = GateDecision.PASS
    item.final_score = 68.5
    item.raw["license_evidence"] = {"captured_at": "2026-09-19T00:00:00Z"}
    return item


def test_candidate_requires_both_rights_gates():
    candidate = _candidate()
    assert candidate_studio_eligibility(candidate).can_download_for_reuse

    candidate.rights_decision = GateDecision.REVIEW
    decision = candidate_studio_eligibility(candidate)
    assert not decision.can_download_for_reuse
    assert decision.route == StudioRoute.BLOCKED


def test_topic_only_trend_never_enters_reuse_intake():
    signal = TrendSignal(
        source=Source.DOUYIN,
        external_id="topic",
        title="trend",
        source_url="https://example.test/topic",
        route=ReuseRoute.TOPIC_ONLY,
    )
    decision = trend_studio_eligibility(signal)
    assert decision.route == StudioRoute.TOPIC_ONLY
    assert not decision.can_download_for_reuse


class _Downloader:
    def download(self, source_url: str, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / "source.mp4"
        path.write_bytes(b"fake")
        return path


class _Audio:
    def extract(self, video_path: Path, output_path: Path) -> Path:
        output_path.write_bytes(b"audio")
        return output_path


class _Scenes:
    def duration(self, video_path: Path) -> float:
        return 42.0

    def detect(self, video_path: Path):
        return [SceneSegment(0.0, 20.0), SceneSegment(20.0, 42.0)]


class _GermanTranscript:
    def transcribe(self, audio_path: Path) -> TranscriptResult:
        return TranscriptResult(
            provider="fake-stt",
            language="de",
            language_probability=0.99,
            segments=[
                TranscriptSegment(0.0, 8.0, "Das ist ein wichtiger Moment."),
                TranscriptSegment(20.0, 30.0, "Hier passiert etwas Überraschendes."),
            ],
        )


class _TurkishAnalyzer:
    def analyze(self, **kwargs) -> UnderstandingResult:
        assert kwargs["source_language"] == "de"
        return UnderstandingResult(
            provider="fake-semantic",
            understanding=TurkishUnderstanding(
                topic_tr="Örnek konu",
                summary_tr="Kaynak dil Almanca olsa da çıktı Türkçe üretildi.",
                key_points_tr=["Önemli olay"],
                channel_category="technology_engineering",
                channel_fit_score=82.0,
                channel_fit_reason_tr="Kanalın teknoloji/merak DNA'sına uyuyor.",
            ),
            highlights=[
                Highlight(
                    start=20.0,
                    end=30.0,
                    score=9.0,
                    reason_tr="Şaşırtıcı ana olay.",
                    transcript_excerpt="Hier passiert etwas Überraschendes.",
                    semantic=True,
                )
            ],
        )


def test_runner_detects_any_source_language_and_outputs_turkish_manifest(tmp_path):
    manifest = StudioRunner(
        downloader=_Downloader(),
        audio_extractor=_Audio(),
        scene_detector=_Scenes(),
        transcriber=_GermanTranscript(),
        analyzer=_TurkishAnalyzer(),
    ).process(_candidate(), tmp_path)

    assert manifest.source_language == "de"
    assert manifest.status == StudioStatus.READY_FOR_EDIT_PLAN
    assert manifest.understanding.summary_tr.startswith("Kaynak dil Almanca")
    assert manifest.highlights[0].semantic is True
    assert manifest.understanding.channel_fit_score == 82.0
    assert (tmp_path / manifest.job_id / "manifest.json").exists()


def test_runner_without_semantic_provider_preserves_work(tmp_path):
    manifest = StudioRunner(
        downloader=_Downloader(),
        audio_extractor=_Audio(),
        scene_detector=_Scenes(),
        transcriber=_GermanTranscript(),
        analyzer=None,
    ).process(_candidate(), tmp_path)

    assert manifest.status == StudioStatus.NEEDS_SEMANTIC_ANALYSIS
    assert manifest.source_language == "de"
    assert manifest.transcript
    assert manifest.highlights
    assert all(not item.semantic for item in manifest.highlights)


def test_studio_queue_is_persistent_and_deduplicated(tmp_path):
    store = SQLiteStore(str(tmp_path / "test.sqlite3"))
    candidate = _candidate()

    assert store.enqueue_studio(candidate) is True
    assert store.enqueue_studio(candidate) is False
    assert store.studio_job_count(StudioStatus.QUEUED) == 1

    claimed = store.claim_next_studio_candidate()
    assert claimed is not None
    assert claimed.source == Source.PEERTUBE
    assert claimed.external_id == "abc"
    assert claimed.license_decision == GateDecision.PASS
    assert store.studio_job_count(StudioStatus.QUEUED) == 0
    assert store.studio_job_count(StudioStatus.PROCESSING) == 1
    store.close()


def test_semantic_provider_auto_is_disabled_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert _build_analyzer("auto", "gpt-5.6-luna") is None


class _OffChannelAnalyzer:
    def analyze(self, **kwargs) -> UnderstandingResult:
        return UnderstandingResult(
            provider="fake-semantic",
            understanding=TurkishUnderstanding(
                topic_tr="Kurumsal toplantı",
                summary_tr="Sıradan kurumsal süreç konuşması.",
                channel_category="outside_channel",
                channel_fit_score=35.0,
                channel_fit_reason_tr="Merak ve görsel hikâye potansiyeli düşük.",
            ),
            highlights=[],
        )


def test_channel_fit_below_60_is_kept_but_not_sent_to_edit_plan(tmp_path):
    manifest = StudioRunner(
        downloader=_Downloader(),
        audio_extractor=_Audio(),
        scene_detector=_Scenes(),
        transcriber=_GermanTranscript(),
        analyzer=_OffChannelAnalyzer(),
        channel_fit_threshold=60.0,
    ).process(_candidate(), tmp_path)

    assert manifest.status == StudioStatus.NOT_CHANNEL_FIT
    assert manifest.understanding.channel_fit_score == 35.0
    assert (tmp_path / manifest.job_id / "manifest.json").exists()
