import json
from pathlib import Path

import pytest

from viraltr_scout.studio.production_models import EditBeat, EditPlan, read_edit_plan, write_edit_plan
from viraltr_scout.studio.production_openai import OpenAIEditPlanner, _validated_beats
from viraltr_scout.studio.production_cli import _resolve_source_video


def _manifest(tmp_path: Path, *, status: str = "ready_for_edit_plan", fit: float = 80.0):
    source_dir = tmp_path / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    video = source_dir / "source.mp4"
    video.write_bytes(b"video")
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "status": status,
                "title": "Test source",
                "author": "Creator",
                "source_url": "https://example.test/source",
                "license_name": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "video_path": str(video),
                "source_language": "de",
                "understanding": {
                    "topic_tr": "İlginç teknoloji",
                    "summary_tr": "Kısa özet",
                    "key_points_tr": ["Nokta"],
                    "why_interesting_tr": ["Şaşırtıcı"],
                    "content_angles_tr": ["Açı"],
                    "channel_category": "technology_engineering",
                    "channel_fit_score": fit,
                },
                "highlights": [
                    {
                        "start": 10.0,
                        "end": 30.0,
                        "score": 9.0,
                        "reason_tr": "Güçlü an",
                        "transcript_excerpt": "Örnek",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path, video


def test_edit_plan_round_trip(tmp_path):
    plan = EditPlan(
        title_tr="Başlık",
        hook_tr="Kanca",
        narration_tr="Anlatım",
        description_tr="Açıklama",
        thumbnail_text_tr="Kısa yazı",
        target_duration_seconds=60,
        beats=[EditBeat(1, 10.0, 18.0, "Anlatım", "Amaç")],
        attribution_text="Kaynak",
    )
    path = tmp_path / "plan.json"
    write_edit_plan(path, plan)
    loaded = read_edit_plan(path)
    assert loaded.title_tr == "Başlık"
    assert loaded.beats[0].source_start == 10.0


def test_validated_beats_stay_inside_highlights_and_cap_15_seconds():
    beats = _validated_beats(
        [
            {
                "order": 7,
                "source_start": 11.0,
                "source_end": 29.0,
                "narration_tr": "A",
                "purpose_tr": "B",
            },
            {
                "order": 2,
                "source_start": 50.0,
                "source_end": 55.0,
                "narration_tr": "Geçersiz",
                "purpose_tr": "Dışarıda",
            },
        ],
        [(10.0, 30.0)],
    )
    assert len(beats) == 1
    assert beats[0].order == 1
    assert beats[0].source_start == 11.0
    assert beats[0].source_end == 26.0


def test_planner_rejects_manifest_before_ready_state(tmp_path):
    manifest, _ = _manifest(tmp_path, status="not_channel_fit", fit=80.0)
    planner = OpenAIEditPlanner(api_key="test")
    with pytest.raises(RuntimeError, match="not ready"):
        planner.create_plan(manifest)


def test_planner_rejects_low_channel_fit_before_api_call(tmp_path):
    manifest, _ = _manifest(tmp_path, fit=59.0)
    planner = OpenAIEditPlanner(api_key="test")
    with pytest.raises(RuntimeError, match="Channel fit"):
        planner.create_plan(manifest)


def test_source_video_resolves_from_manifest(tmp_path):
    manifest_path, video = _manifest(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert _resolve_source_video(manifest, manifest_path) == video
