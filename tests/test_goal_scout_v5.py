import copy
from pathlib import Path

import pytest

from viraltr_scout.goal_scout import GoalError
from viraltr_scout.goal_scout.model import load_json


# ---------- Aşama A voice (SSML) ----------
def test_ssml_escapes_text_and_marks_pauses_and_goal_call():
    from viraltr_scout.goal_scout.voice import narration_ssml
    ssml = narration_ssml("Vuruyor... Gol, gol, gol! <b>&")
    assert ssml.startswith("<speak") and 'xml:lang="tr-TR"' in ssml
    assert '<break time="380ms"/>' in ssml
    assert '<prosody pitch="+15%" volume="+40%" rate="+10%">Gol, gol, gol!</prosody>' in ssml
    assert "<b>" not in ssml and "&lt;b&gt;" in ssml and "&amp;" in ssml
    assert '<prosody rate="+12%">' in ssml


def test_ssml_needs_text_and_keeps_plain_sentences():
    from viraltr_scout.goal_scout.voice import narration_ssml
    with pytest.raises(GoalError):
        narration_ssml("  ")
    plain = narration_ssml("Maç üç bir bitti.")
    assert "break" not in plain and "pitch" not in plain and "Maç üç bir bitti." in plain
    for calm in ("Bu golcü harika.", "Türkiye'nin ilk golü.", "Sence en güzel gol hangisi?", "Puskás ödüllü Türk golü!"):
        assert "pitch" not in narration_ssml(calm), calm
    assert "pitch" in narration_ssml("Ne gol! Harika.")


def test_v4_voice_style_is_validated():
    from viraltr_scout.goal_scout.render import render_original
    goal = {"production_status": "x"}
    with pytest.raises(Exception):
        render_original(goal, {}, managed_root=Path("."), output=Path("x.mp4"), ffmpeg=Path("f"), ffprobe=Path("p"),
                        run_name="r", layout="v4", voice_style="B")


# ---------- v5 geometry and template ----------
def _content(spec):
    starts = list(spec["beats"])
    ends = starts[1:] + [spec["duration"]]
    return {"duration_seconds": spec["duration"],
            "storyboard": [{"start": s, "end": e, "screen_text": "x", "narration": "Vuruyor... Gol, gol, gol!" if i == spec["goal_beat"] else "metin"}
                           for i, (s, e) in enumerate(zip(starts, ends))]}


def test_projection_puts_goal_far_and_near_pitch_low():
    from viraltr_scout.goal_scout.render_v5 import project
    gx, gy = project(34, 0)
    nx, ny = project(34, 30)
    assert ny > gy and abs(gx - nx) < 1e-6
    assert project(40, 10)[0] > project(34, 10)[0]
    assert project(34, 10, 2)[1] < project(34, 10, 0)[1]
    with pytest.raises(GoalError):
        project(34, 60)


def test_quaresma_template_is_valid_and_ends_in_far_corner():
    from viraltr_scout.goal_scout.render_v5 import POST_L, POST_R, QUARESMA_V5, ball_at, check_v5
    spec = QUARESMA_V5
    check_v5(_content(spec), spec)
    x, y, z = ball_at(spec["ball"], spec["goal_at"])
    assert POST_L < x < POST_R and y < 0 and 0 < z < 2.44
    start = spec["ball"][-1][3]
    assert start[0] > 34 and x < 34          # struck from the right, finishes at the far (left) post side
    assert ball_at(spec["ball"], 0)[:2] == spec["ball"][0][3]
    assert "TEMSİLİ" in spec["label"] and spec["estimated"]


def test_outside_of_right_foot_curl_bows_toward_far_side():
    from viraltr_scout.goal_scout.render_v5 import QUARESMA_V5
    t0, t1, kind, a, b, c, *_ = QUARESMA_V5["ball"][-1]
    # Control point lies on the far-post side of the straight line (ball starts wide, curls back in).
    cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    assert kind == "shot" and cross < 0


def test_v5_rejects_bad_paths_and_cuts():
    from viraltr_scout.goal_scout.render_v5 import QUARESMA_V5, check_v5
    bad = copy.deepcopy(QUARESMA_V5)
    bad["ball"] = (bad["ball"][0], (bad["ball"][1][0], bad["ball"][1][1], "carry", (1.0, 1.0)) + bad["ball"][1][4:]) + bad["ball"][2:]
    with pytest.raises(GoalError, match="continuous"):
        check_v5(_content(bad), bad)
    bad = copy.deepcopy(QUARESMA_V5)
    bad["hard_cuts"] = (2, 14.0, 23, 28)
    with pytest.raises(GoalError, match="cut"):
        check_v5(_content(bad), bad)
    bad = copy.deepcopy(QUARESMA_V5)
    last = bad["ball"][-1]
    bad["ball"] = bad["ball"][:-1] + ((last[0], last[1], last[2], last[3], (40.0, -0.4)) + last[5:],)
    with pytest.raises(GoalError, match="inside the goal"):
        check_v5(_content(bad), bad)
    bad = copy.deepcopy(QUARESMA_V5)
    bad["label"] = "CANLANDIRMA"
    with pytest.raises(GoalError, match="label"):
        check_v5(_content(bad), bad)


def test_world_time_hook_live_replay_outro():
    from viraltr_scout.goal_scout.render_v5 import QUARESMA_V5 as s, world_time
    assert world_time(s, 0)[1] == "hook" and world_time(s, 0)[0] == s["hook_world"][0]
    assert world_time(s, 1.9) == (s["goal_at"], "hook")
    assert world_time(s, 10) == (10, "live")
    assert world_time(s, 23)[1] == "replay" and world_time(s, 27.99)[0] < s["replay"][3]
    assert world_time(s, 30) == (s["outro_world"], "outro")


def test_goal_call_audio_starts_exactly_when_ball_reaches_net():
    from viraltr_scout.goal_scout.render_v5 import QUARESMA_V5 as s, audio_clips, split_goal_call
    assert split_goal_call("Dış üçüncüyle vuruyor... Gol, gol, gol!") == ("Dış üçüncüyle vuruyor...", "Gol, gol, gol!")
    assert split_goal_call("Golcü koşuyor") == ("Golcü koşuyor", "")
    clips = audio_clips(_content(s), s)
    starts = [c[0] for c in clips]
    assert s["goal_at"] in starts and starts == sorted(starts)
    call = [c for c in clips if c[0] == s["goal_at"]][0]
    assert call[1].lower().startswith("gol") and call[2] == s["beats"][s["goal_beat"] + 1]


def test_quaresma_pilot_content_matches_template_if_present():
    from viraltr_scout.goal_scout.render_v5 import QUARESMA_V5, check_v5
    pilot = Path(__file__).resolve().parents[1] / "data" / "goal_scout" / "research" / "pilot-quaresma-v5.json"
    if pilot.exists():
        check_v5(load_json(pilot.read_text(encoding="utf-8")), QUARESMA_V5)


def test_v5_spec_lookup_refuses_unknown_goals():
    from viraltr_scout.goal_scout.render_v5 import v5_spec_for
    assert v5_spec_for({"player": "Ricardo Quaresma", "match_date": "2018-02-25", "minute": "77"})["goal_beat"] == 4
    with pytest.raises(GoalError, match="template"):
        v5_spec_for({"player": "X", "match_date": "2018-02-25", "minute": "77"})
