import json
import os
import time
from pathlib import Path

import pytest

from viraltr_scout.models import GateDecision, Source, Track, VideoCandidate
from viraltr_scout.storage.sqlite import SQLiteStore
from viraltr_scout.studio import auto_cli, production_cli
from viraltr_scout.studio.auto_cli import run_auto
from viraltr_scout.studio.models import StudioStatus, TranscriptSegment
from viraltr_scout.studio.production_models import EditBeat, EditPlan, write_edit_plan
from viraltr_scout.studio.run_lock import RunLock, RunLockBusy
from viraltr_scout.studio.semantic_openai import _format_transcript


def _candidate(external_id: str = "abc") -> VideoCandidate:
    item = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id=external_id,
        title="Example",
        source_url="https://example.test/video",
        author="Creator",
        license_name="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
    )
    item.license_decision = GateDecision.PASS
    item.rights_decision = GateDecision.PASS
    return item


def _auto(tmp_path: Path, **kwargs):
    params = dict(
        repo="owner/repo",
        db_path=tmp_path / "viraltr.sqlite3",
        work_dir=tmp_path / "studio",
        inbox_dir=tmp_path / "inbox",
        do_sync=False,
    )
    params.update(kwargs)
    return run_auto(**params)


# --- run lock -------------------------------------------------------------


def test_run_lock_blocks_second_holder_and_releases(tmp_path):
    path = tmp_path / "worker.lock"
    with RunLock(path):
        assert path.exists()
        with pytest.raises(RunLockBusy):
            RunLock(path).acquire()
    assert not path.exists()
    with RunLock(path):
        pass


def test_run_lock_takes_over_stale_lock(tmp_path):
    path = tmp_path / "worker.lock"
    path.write_text("{}", encoding="utf-8")
    old = time.time() - 7 * 3600
    os.utime(path, (old, old))

    with RunLock(path, stale_seconds=6 * 3600):
        assert json.loads(path.read_text(encoding="utf-8"))["pid"] == os.getpid()


def test_auto_worker_skips_when_another_worker_holds_lock(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    store = SQLiteStore(str(tmp_path / "viraltr.sqlite3"))
    store.enqueue_studio(_candidate())
    store.close()

    with RunLock(auto_cli.default_lock_path(tmp_path / "studio")):
        result = _auto(tmp_path, do_produce=False)

    assert result["skipped"] is True
    store = SQLiteStore(str(tmp_path / "viraltr.sqlite3"))
    assert store.studio_job_count(StudioStatus.QUEUED) == 1
    store.close()


def test_auto_worker_releases_lock_after_run(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    _auto(tmp_path, do_produce=False)
    assert not auto_cli.default_lock_path(tmp_path / "studio").exists()


# --- stale processing recovery ---------------------------------------------


def _make_processing(store: SQLiteStore, candidate: VideoCandidate, *, hours_ago: float):
    store.enqueue_studio(candidate)
    assert store.claim_next_studio_candidate() is not None
    stamp = time.strftime(
        "%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - hours_ago * 3600)
    )
    store.connection.execute(
        "UPDATE studio_jobs SET updated_at = ? WHERE external_id = ?",
        (stamp, candidate.external_id),
    )
    store.connection.commit()


def test_stale_processing_is_requeued_once_then_failed(tmp_path):
    store = SQLiteStore(str(tmp_path / "db.sqlite3"))
    _make_processing(store, _candidate(), hours_ago=7)

    assert store.recover_stale_processing(older_than_seconds=6 * 3600) == {
        "requeued": 1,
        "failed": 0,
    }
    assert store.studio_job_count(StudioStatus.QUEUED) == 1

    # Claimed again and stuck again -> give up instead of looping forever.
    assert store.claim_next_studio_candidate() is not None
    store.connection.execute(
        "UPDATE studio_jobs SET updated_at = '2000-01-01T00:00:00+00:00'"
    )
    store.connection.commit()
    assert store.recover_stale_processing(older_than_seconds=6 * 3600) == {
        "requeued": 0,
        "failed": 1,
    }
    assert store.studio_job_count(StudioStatus.FAILED) == 1
    store.close()


def test_recent_processing_is_left_alone(tmp_path):
    store = SQLiteStore(str(tmp_path / "db.sqlite3"))
    _make_processing(store, _candidate(), hours_ago=1)

    assert store.recover_stale_processing(older_than_seconds=6 * 3600) == {
        "requeued": 0,
        "failed": 0,
    }
    assert store.studio_job_count(StudioStatus.PROCESSING) == 1
    store.close()


# --- paid-stage retry cap ----------------------------------------------------


def _ready_manifest(work_dir: Path, job: str = "job1") -> Path:
    path = work_dir / job / "manifest.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "status": "ready_for_edit_plan",
                "understanding": {"channel_fit_score": 80.0},
                "highlights": [{"start": 0.0, "end": 20.0}],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_failed_production_is_not_retried_after_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-not-a-real-key")
    manifest = _ready_manifest(tmp_path / "studio")
    calls = []

    def failing_produce(path, **kwargs):
        calls.append(path)
        raise RuntimeError("render exploded")

    monkeypatch.setattr(auto_cli, "produce_manifest", failing_produce)

    for _ in range(4):
        result = _auto(tmp_path)

    assert len(calls) == 2
    assert result["skipped_after_failures"] == [
        {"manifest_path": str(manifest), "stage": "production"}
    ]
    attempts = json.loads((manifest.parent / "auto_attempts.json").read_text("utf-8"))
    assert attempts["production"]["failures"] == 2
    assert "render exploded" in attempts["production"]["last_error"]


def test_failed_semantic_reanalysis_is_not_retried_after_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-not-a-real-key")
    path = tmp_path / "studio" / "job1" / "manifest.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"status": "needs_semantic_analysis"}), encoding="utf-8")
    calls = []

    def failing_reanalyze(manifest_path, **kwargs):
        calls.append(manifest_path)
        raise RuntimeError("HTTP 500")

    monkeypatch.setattr(auto_cli, "reanalyze_manifest", failing_reanalyze)

    for _ in range(3):
        _auto(tmp_path)

    assert len(calls) == 2


# --- production reuse --------------------------------------------------------


def _plan() -> EditPlan:
    return EditPlan(
        title_tr="Başlık",
        hook_tr="Kanca",
        narration_tr="Özgün Türkçe anlatım.",
        description_tr="Açıklama",
        thumbnail_text_tr="Yazı",
        beats=[EditBeat(1, 0.0, 5.0, "Anlatım", "Amaç")],
    )


class _NoPaidCalls:
    def __init__(self, *args, **kwargs):
        raise AssertionError("paid OpenAI client must not be constructed")


class _FakeRenderer:
    def __init__(self, **kwargs):
        pass

    def render(self, *, output_path: Path, **kwargs) -> Path:
        output_path.write_bytes(b"mp4")
        return output_path

    def extract_thumbnail(self, *, output_path: Path, **kwargs) -> Path:
        output_path.write_bytes(b"jpg")
        return output_path


def _manifest_with_video(tmp_path: Path) -> Path:
    video = tmp_path / "source" / "source.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"video_path": str(video)}), encoding="utf-8")
    return manifest


def test_retry_reuses_existing_plan_and_narration_without_paid_calls(tmp_path, monkeypatch):
    manifest = _manifest_with_video(tmp_path)
    output = tmp_path / "production"
    write_edit_plan(output / "edit_plan.json", _plan())
    (output / "narration.wav").write_bytes(b"wav")

    monkeypatch.setattr(production_cli, "OpenAIEditPlanner", _NoPaidCalls)
    monkeypatch.setattr(production_cli, "OpenAITurkishTTS", _NoPaidCalls)
    monkeypatch.setattr(production_cli, "FFmpegVerticalRenderer", _FakeRenderer)

    result = production_cli.produce_manifest(manifest)

    assert result["status"] == "draft_ready"
    assert result["plan_reused"] is True
    assert result["narration_reused"] is True


def test_missing_source_video_fails_before_paid_tts(tmp_path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"video_path": str(tmp_path / "gone.mp4")}), "utf-8")
    write_edit_plan(tmp_path / "production" / "edit_plan.json", _plan())

    monkeypatch.setattr(production_cli, "OpenAIEditPlanner", _NoPaidCalls)
    monkeypatch.setattr(production_cli, "OpenAITurkishTTS", _NoPaidCalls)

    with pytest.raises(FileNotFoundError):
        production_cli.produce_manifest(manifest)


def test_empty_plan_file_is_not_reused(tmp_path):
    path = tmp_path / "edit_plan.json"
    write_edit_plan(path, EditPlan())
    assert production_cli._reusable_plan(path) is None


# --- transcript cap ------------------------------------------------------------


def test_transcript_is_capped_with_marker():
    segments = [
        TranscriptSegment(start=float(i), end=float(i) + 1.0, text="x" * 100)
        for i in range(100)
    ]
    text = _format_transcript(segments, max_chars=1000)

    assert len(text) < 1500
    assert text.startswith("[0.00-1.00]")
    assert "gönderilmedi" in text.splitlines()[-1]


def test_short_transcript_is_unchanged():
    segments = [TranscriptSegment(start=0.0, end=2.0, text="Merhaba")]
    assert _format_transcript(segments, max_chars=1000) == "[0.00-2.00] Merhaba"
