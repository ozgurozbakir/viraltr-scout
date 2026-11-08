"""Local original diagrams + Windows Turkish speech + CPU FFmpeg pilot.

Pillow is an optional render dependency; the data/CLI layer uses stdlib only.
Never downloads media. All spatial coordinates are illustrative, not tracking.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import wave
from pathlib import Path

from .model import GoalError, production_gate
from .storage import Budget, reserve


# Audio mastering for v3/v4/cards (GOAL-012, Nova decision): one-pass loudnorm can overshoot (Mert v4/v4.1
# measured +0.8 dBTP). A 4x-oversampled brick-wall limiter after loudnorm keeps true peak under the
# -1.0 dBTP ceiling with margin for AAC encoding; auto-level is off so loudness is not pushed back up.
TRUE_PEAK_CEILING_DBTP = -1.0
LIMITER_DBFS = -3.0


def master_audio_chain(*, lra: int, duration: float) -> str:
    limit = round(10 ** (LIMITER_DBFS / 20), 4)
    # GOAL-013: band-limit before the limiter. AAC-LC at 128 kb/s low-passes internally; removing that band after
    # the limiter re-created +3 dB overshoot on the SSML voice mix (Mert v4.3 draft: limiter out -3.0, AAC +0.2 dBTP).
    return (f"loudnorm=I=-16:TP=-1.5:LRA={lra},lowpass=f=15000:poles=2,aresample=192000,"
            f"alimiter=limit={limit}:attack=1:release=50:level=disabled,aresample=48000,"
            f"apad,atrim=0:{duration}")


def probe_output(path: Path, ffprobe: Path):
    completed = subprocess.run([str(ffprobe), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                               capture_output=True, text=True, check=True, timeout=60)
    data = json.loads(completed.stdout)
    video = [s for s in data["streams"] if s["codec_type"] == "video"]
    audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
    duration = float(data["format"]["duration"])
    if len(video) != 1 or len(audio) != 1 or not 20 <= duration <= 45:
        raise GoalError("Pilot needs one video/audio stream and duration 20..45 seconds")
    v = video[0]
    if (v["width"], v["height"], v["codec_name"], v["pix_fmt"]) != (1080, 1920, "h264", "yuv420p") or audio[0]["codec_name"] != "aac":
        raise GoalError("Pilot requires 1080x1920 H264/yuv420p + AAC")
    if path.stat().st_size > 64*1024**2:
        raise GoalError("Pilot exceeds 64 MiB output ceiling")
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return {"duration_seconds": duration, "width": v["width"], "height": v["height"],
            "video_codec": v["codec_name"], "audio_codec": audio[0]["codec_name"],
            "bytes": path.stat().st_size, "sha256": sha, "review_required": True}


def synthesize_windows(narration: str, folder: Path, speech_shell: Path | None = None):
    import shutil
    executable = str(speech_shell) if speech_shell else (shutil.which("pwsh") or shutil.which("powershell"))
    if not executable:
        raise GoalError("Local PowerShell speech host missing")
    script = folder / "speech.ps1"
    text = folder / "narration.txt"
    wav = folder / "narration.wav"
    for target in (script, text, wav):
        if target.exists():
            raise FileExistsError(target)
    text.write_text(narration, encoding="utf-8")
    speech_code='''$TextPath=$env:VIRALTR_SPEECH_TEXT
$WavePath=$env:VIRALTR_SPEECH_WAVE
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$voice=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  $voice.SelectVoice('Microsoft Tolga')
  $voice.Rate=0
  $voice.SetOutputToWaveFile($WavePath)
  $voice.Speak([System.IO.File]::ReadAllText($TextPath,[System.Text.Encoding]::UTF8))
} finally { $voice.Dispose() }
'''
    script.write_text(speech_code, encoding="utf-8-sig")
    import os
    env = os.environ.copy()
    env.update(VIRALTR_SPEECH_TEXT=str(text), VIRALTR_SPEECH_WAVE=str(wav))
    # Fixed code, file paths via environment, narration remains data. No execution-policy change.
    subprocess.run([executable, "-NoProfile", "-Command", speech_code], check=True,
                   capture_output=True, text=True, timeout=120, env=env)
    with wave.open(str(wav)) as audio:
        duration = audio.getnframes()/audio.getframerate()
    return wav, duration


# v3 layout (Lyra, GOAL-003): Shorts-safe label zone, attacking-third pitch, 48 kHz audio.
# Shorts UI covers roughly the bottom fifth and a right-hand button column, so v3 keeps the
# representative-animation label and sources in the top text band and nothing essential below SAFE_BOTTOM.
V3_SAFE_BOTTOM = 1530
V3_LABEL_TOP = 606
V3_PITCH = (64, 680, 944, 1430)
# Start seconds of the reviewed 8-beat Lyra storyboard; slots sized from measured Tolga speech per beat.
V3_BEATS = (0, 4, 8, 13, 17, 21, 25, 28)
V3_DURATION = 33
V3_GOAL_BEAT = 4  # first beat showing the post-goal score


def scoreline(goal: dict, *, after_goal: bool, full_time: bool, abbr=("TÜR", "GÜR")) -> str:
    home, away = abbr
    if full_time:
        return f"MS  {home} {goal['final_score']} {away}"
    return f"{home} {goal['score_after'] if after_goal else goal['score_before']} {away}"


def v3_scoreline(goal: dict, beat_index: int) -> str:
    return scoreline(goal, after_goal=beat_index >= V3_GOAL_BEAT, full_time=beat_index >= 6)


# v4 layout (Lyra, GOAL-003, Özgür request): commentator-style narration, attack build-up -> goal -> short
# celebration. Every ball movement starts and finishes inside one scene, so no action is cut by a scene change.
# Synthetic pink-noise crowd (generated by FFmpeg, no third-party audio) swells at the goal.
V4_BEATS = (0, 4, 8, 12, 16, 20, 24, 27)
V4_DURATION = 32
V4_GOAL_AT = 13.0   # ball reaches the net; beat 4 is split here so "GOL!" never appears before the ball arrives
V4_NET = (546, 735)
V4_BEAT_START_BALL = 4  # ball sprite appears with the build-up scene, resting at the first passer
# (start_s, end_s, from_xy, to_xy) — illustrative, not measured tracking data.
V4_BALL = (
    (4.3, 5.5, (300, 1180), (150, 920)),    # build-up pass to the left wing
    (5.7, 7.6, (150, 920), (500, 868)),     # cross
    (8.4, 10.0, (500, 868), (560, 1050)),   # headed clearance to the edge of the box
    (12.2, V4_GOAL_AT, (560, 1050), V4_NET),  # volley into the net
)
V4_CROWD = ("if(lt(t,12.9),0.2,if(lt(t,13.3),0.2+(t-12.9)*1.75,"
            "if(lt(t,17),0.9,if(lt(t,20),0.9-(t-17)*0.2333,0.2))))")

# Per-goal v4 templates (GOAL-005). All coordinates are schematic, on the attacking-third pitch drawn by
# draw_scene (goal at top, y=700..720). Only facts verified in the goal record or its sources are drawn as
# named events; unknown details (e.g. corner side) are shown schematically and labelled "ŞEMATİK / ÖLÇEKSİZ".
MERT_PLAYERS = ((150, 900, "ORTA"), (560, 1080, "MERT"), (300, 1180, ""))
MERT_DEFENDERS = ((504, 750), (500, 868), (380, 915), (650, 905), (700, 1150))


def mert_v4_spec():
    return {
        "beats": V4_BEATS, "duration": V4_DURATION, "goal_beat": 3, "goal_at": V4_GOAL_AT, "net": V4_NET,
        "ball": V4_BALL, "ball_from": V4_BEAT_START_BALL, "crowd": V4_CROWD,
        "abbr": ("TÜR", "GÜR"), "source_label": "TEMSİLİ CANLANDIRMA  •  Kaynak: UEFA, TFF", "date_label": "18.06.2024",
        "players": MERT_PLAYERS, "defenders": MERT_DEFENDERS, "ring": (560, 1080), "ring_beats": (2, 3),
        "arrows": {1: (((300, 1150), (165, 948), True), ((180, 912), (470, 872), True)),
                   2: (((505, 890), (552, 1040), True),),
                   3: (((560, 1050), (546, 760), False),)},
        "gol_text": (612, 752),
        # Enabled 2026-11-08 at the user's request (v4.1); the earlier v4 file showed the goal call early.
        "hold_goal_caption": True,
    }


HAMIT_V4 = {
    # Verified: Emre Belözoğlu corner -> Hamit Altıntop right-footed volley from ~25 m at the edge of the
    # area, 26', 1-0 -> 2-0, final 3-0 (UEFA, AP/Fox Sports, ESPN). Corner side and exact target: not stated.
    "beats": (0, 3, 7, 12, 16, 21, 24, 27), "duration": 32, "goal_beat": 3, "goal_at": 13.9, "net": (470, 735),
    "ball": ((9.0, 11.2, (100, 728), (545, 1015)),   # Emre's corner, dropping to the edge of the area
             (13.2, 13.9, (545, 1015), (470, 735))),  # first-time volley into the net
    "ball_from": 7,
    "crowd": ("if(lt(t,13.8),0.2,if(lt(t,14.2),0.2+(t-13.8)*1.75,"
              "if(lt(t,18),0.9,if(lt(t,21),0.9-(t-18)*0.2333,0.2))))"),
    "abbr": ("TÜR", "KAZ"), "source_label": "TEMSİLİ CANLANDIRMA  •  Kaynak: UEFA, AP, ESPN", "date_label": "03.09.2010",
    "players": ((100, 728, "EMRE"), (545, 1040, "HAMİT"), (470, 880, ""), (625, 885, "")),
    "defenders": ((504, 750), (430, 835), (585, 830), (500, 925), (360, 930), (660, 950)),
    "ring": (545, 1040), "ring_beats": (2, 3),
    "arrows": {2: (((130, 742), (520, 1000), True),),
               3: (((545, 1010), (474, 762), False),)},
    "gol_text": (560, 752),
    # Before the ball reaches the net, the caption stops before the goal call ("Gol, gol, gol!").
    "hold_goal_caption": True,
}
V4_SPECS = {("Mert Müldür", "2024-06-18", "25"): mert_v4_spec, ("Hamit Altıntop", "2010-09-03", "26"): lambda: HAMIT_V4}


def caption_before_goal_call(narration: str) -> str:
    """Caption text up to (not including) the first 'gol' word, so the call never appears before the ball arrives."""
    import re
    match = re.search(r"\bgol\b", narration, flags=re.IGNORECASE)
    head = narration[:match.start()].strip() if match else narration
    return head or narration


def v4_spec_for(goal: dict) -> dict:
    factory = V4_SPECS.get((goal["player"], goal["match_date"], goal["minute"]))
    if factory is None:
        raise GoalError("No reviewed v4 template for this goal")
    return factory()


def ball_position(segments, t: float):
    """Piecewise-linear ball position; holds still between and after segments."""
    pos = segments[0][2]
    for t0, t1, start, end in segments:
        if t < t0:
            return pos
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            return (start[0] + (end[0] - start[0]) * f, start[1] + (end[1] - start[1]) * f)
        pos = end
    return pos


def ball_expression(segments, axis: int, offset: int = 24) -> str:
    """FFmpeg overlay expression equivalent to ball_position (centre minus sprite half-size)."""
    expr = f"{segments[-1][3][axis]}"
    for t0, t1, start, end in reversed(segments):
        rate = (end[axis] - start[axis]) / (t1 - t0)
        expr = f"if(lt(t,{t1}),{start[axis]}+(t-{t0})*{rate:.6f},{expr})"
        expr = f"if(lt(t,{t0}),{start[axis]},{expr})"
    return f"({expr})-{offset}"


def check_v4_storyboard(content: dict, spec: dict | None = None):
    spec = spec or mert_v4_spec()
    beats, duration, ball = spec["beats"], spec["duration"], spec["ball"]
    check_storyboard(content, beats, duration, "v4")
    ends = beats[1:] + (duration,)
    for previous, current in zip(ball, ball[1:]):
        if previous[3] != current[2] or previous[1] > current[0]:
            raise GoalError("Ball path must be continuous and in time order")
    for t0, t1, _, _ in ball:
        if not any(s <= t0 and t1 <= e for s, e in zip(beats, ends)):
            raise GoalError("A ball movement would be cut by a scene change")
    g = spec["goal_beat"]
    if ball[-1][1] != spec["goal_at"] or ball[-1][3] != spec["net"] or not beats[g] < spec["goal_at"] < ends[g]:
        raise GoalError("The ball must reach the net inside the goal scene, at goal_at")
    if not beats[0] <= spec["ball_from"] <= ball[0][0]:
        raise GoalError("Ball sprite must appear before its first movement")


def check_v3_storyboard(content: dict):
    check_storyboard(content, V3_BEATS, V3_DURATION, "v3")


def check_storyboard(content: dict, starts: tuple, duration: int, name: str):
    beats = content["storyboard"]
    if tuple(b["start"] for b in beats) != starts or content["duration_seconds"] != duration:
        raise GoalError(f"{name} layout expects the reviewed {len(starts)}-beat, {duration}-second storyboard")
    if [b["end"] for b in beats] != list(starts[1:]) + [duration]:
        raise GoalError(f"{name} storyboard beats must end where the next beat starts")
    for beat in beats:
        narration = beat.get("narration")
        if not isinstance(narration, str) or not narration.strip():
            raise GoalError(f"{name} needs spoken narration for every beat")
        text = beat["screen_text"] + narration
        # Emoji, arrows, misc symbols/dingbats and variation selectors are absent from Arial; math signs are fine.
        if any(ord(ch) > 0xFFFF or 0x2190 <= ord(ch) <= 0x21FF or 0x2600 <= ord(ch) <= 0x27BF
               or 0x2B00 <= ord(ch) <= 0x2BFF or 0xFE00 <= ord(ch) <= 0xFE0F for ch in text):
            raise GoalError("Storyboard text contains symbols/emoji missing from the render font")


def render_original(goal: dict, content: dict, *, managed_root: Path, output: Path,
                    ffmpeg: Path, ffprobe: Path, run_name: str, budget=Budget(), speech_shell: Path | None = None,
                    layout: str = "v2", voice_style: str | None = None):
    """voice_style "A" (GOAL-013): same local Tolga voice via SSML: faster tempo, real pauses, louder goal call."""
    from PIL import Image, ImageDraw, ImageFont
    from .studio import export_edit_plan
    if layout not in ("v2", "v3", "v4"):
        raise GoalError("Unknown layout")
    production_gate(goal, "original_graphics")
    if voice_style not in (None, "A") or (voice_style and layout not in ("v3", "v4")):
        raise GoalError("voice_style 'A' is available for v3/v4 per-beat narration only")
    spec = None
    if layout == "v3":
        check_v3_storyboard(content)
    elif layout == "v4":
        spec = v4_spec_for(goal)  # reviewed per-goal template; unknown goals are refused
        check_v4_storyboard(content, spec)
    # v2/v3 diagram templates support the reviewed Mert volley storyboard only.
    if layout != "v4" and (goal["player"] != "Mert Müldür" or goal["minute"] != "25" or goal["match_date"] != "2024-06-18"):
        raise GoalError("This original diagram template is specific to the Mert 2024 volley")
    if not run_name.isalnum():
        raise GoalError("Alphanumeric unique run name required")
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    duration = content["duration_seconds"]
    if not 20 <= duration <= 45:
        raise GoalError("Pilot duration outside 20..45 seconds")
    with reserve(managed_root, "temp", 64*1024**2, budget) as temp:
        folder = temp / run_name
        folder.mkdir(exist_ok=False)
        # Validates times and creates an inert compatible Studio edit plan.
        export_edit_plan(goal, content, folder / "studio-plan.json")
        beat_wavs = []
        if layout in ("v3", "v4"):
            # One synthesis per beat, each padded to its slot, so speech stays in sync with the screen.
            speech_seconds = 0.0
            for i, beat in enumerate(content["storyboard"]):
                sub = folder / f"beat{i:02d}"
                sub.mkdir()
                if voice_style == "A":
                    from .voice import synthesize_ssml
                    beat_wav, seconds = synthesize_ssml(beat["narration"], sub, speech_shell)
                else:
                    beat_wav, seconds = synthesize_windows(beat["narration"], sub, speech_shell)
                slot = beat["end"] - beat["start"]
                if seconds > slot - 0.1:
                    raise GoalError(f"Beat {i+1} narration {seconds:.1f}s exceeds its {slot}s slot; retained for review")
                beat_wavs.append((beat_wav, slot))
                speech_seconds += seconds
        else:
            wav, speech_seconds = synthesize_windows(content["narration"], folder, speech_shell)
            if speech_seconds > duration-0.5:
                raise GoalError(f"Narration {speech_seconds:.1f}s exceeds pilot {duration}s; retained for review")
        fonts = Path("C:/Windows/Fonts")
        def font(size, bold=False):
            return ImageFont.truetype(str(fonts/("arialbd.ttf" if bold else "arial.ttf")),size)
        navy, white, mint, muted = "#091724", "#f3f6fa", "#7df2c2", "#9eb0be"
        def wrapped(draw, text, x, y, size, width, color=white, bold=False):
            f=font(size,bold)
            lines=[]; line=""
            for word in text.split():
                trial=(line+" "+word).strip()
                if draw.textlength(trial,font=f)>width and line:
                    lines.append(line); line=word
                else: line=trial
            if line: lines.append(line)
            for line in lines:
                draw.text((x,y),line,font=f,fill=color); y+=int(size*1.24)
            return y
        beats=content["storyboard"]
        concat=[]

        def arrow(d, start, end, color, width=6, dashed=False):
            import math
            (x0, y0), (x1, y1) = start, end
            length = math.hypot(x1-x0, y1-y0)
            ux, uy = (x1-x0)/length, (y1-y0)/length
            if dashed:
                pos = 0.0
                while pos < length-30:
                    seg = min(pos+22, length-30)
                    d.line((x0+ux*pos, y0+uy*pos, x0+ux*seg, y0+uy*seg), fill=color, width=width)
                    pos += 38
            else:
                d.line((x0, y0, x1-ux*24, y1-uy*24), fill=color, width=width)
            px, py = -uy, ux
            d.polygon([(x1, y1), (x1-ux*34+px*15, y1-uy*34+py*15), (x1-ux*34-px*15, y1-uy*34-py*15)], fill=color)

        def draw_ball(d, centre):
            x, y0 = centre
            d.ellipse((x-21,y0-21,x+21,y0+21),fill=white,outline="#162733",width=3)
            d.regular_polygon((x,y0,9),n_sides=5,fill="#243947")

        def v3_overlay(d, i):
            if i == 2:
                arrow(d,(180,895),(470,866),"#c1d8d0",width=5,dashed=True)   # cross
                arrow(d,(505,890),(552,1040),"#c1d8d0",width=5,dashed=True)  # headed clearance
            if i in (3,4):
                arrow(d,(560,1050),(546,732),mint)                           # volley
            if i == 4:
                d.text((610,760),"GOL!",font=font(56,True),fill=mint)

        def v4_overlay(d, i, part):
            g = spec["goal_beat"]
            for start, end, dashed in spec["arrows"].get(i, ()):
                if dashed:
                    arrow(d,start,end,"#c1d8d0",width=5,dashed=True)  # pass / cross / corner / clearance
                else:
                    arrow(d,start,end,mint)                           # shot
            if (i == g and part == "b") or i > g:
                draw_ball(d, spec["net"])                             # ball stays in the net
            if i == g and part == "b":
                d.text(spec["gol_text"],"GOL!",font=font(64,True),fill=mint)
            if i == g + 1:
                # Short celebration card over the pitch: original confetti dots, no photos/logos.
                seed = 12345
                for _ in range(70):
                    seed = (seed * 1103515245 + 12345) % 2**31
                    cx = 100 + seed % 820
                    seed = (seed * 1103515245 + 12345) % 2**31
                    cy = 700 + seed % 700
                    colour = ("#ed4a67", white, mint)[seed % 3]
                    d.ellipse((cx-7,cy-7,cx+7,cy+7),fill=colour)
                d.rounded_rectangle((150,930,854,1190),radius=28,fill="#0c2a24",outline=mint,width=5)
                for text, size, y0 in (("GOL!", 104, 950), (f"TÜRKİYE {goal['score_after']}", 58, 1085)):
                    f = font(size, True)
                    d.text((502-d.textlength(text,font=f)/2,y0),text,font=f,fill=mint if size > 100 else white)

        def draw_scene(d, i, beat, score, ring, overlay, *, players=MERT_PLAYERS, defenders=MERT_DEFENDERS,
                       ring_at=(560, 1080), label="TEMSİLİ CANLANDIRMA  •  Kaynak: UEFA, TFF", date_label="18.06.2024",
                       caption=None):
            # Header, progress (top: never under Shorts UI), scoreline chip.
            d.rounded_rectangle((64,90,640,148),radius=15,fill="#18352e")
            d.text((88,101),"VIRALTR  /  GOL HİKÂYELERİ",font=font(29,True),fill=mint)
            sf=font(30,True)
            d.rounded_rectangle((660,90,944,148),radius=15,fill="#1d2e3d")
            d.text((802-d.textlength(score,font=sf)/2,99),score,font=sf,fill=white)
            progress=(i+1)/len(beats)
            d.rounded_rectangle((64,168,944,176),radius=4,fill="#263c4d")
            d.rounded_rectangle((64,168,64+int(880*progress),176),radius=4,fill=mint)
            d.text((64,200),f"{i+1:02d}  /  {len(beats):02d}",font=font(30),fill=muted)
            y=wrapped(d,beat["screen_text"],64,250,72,870,bold=True)
            # Caption = this beat's narration (Lyra storyboard 'detail' is a production note, not screen text).
            caption_end=wrapped(d,beat["narration"] if caption is None else caption,64,y+22,34,870,color=muted)
            if caption_end > V3_LABEL_TOP - 10:
                raise GoalError(f"Beat {i+1} text would cover the representative-animation label")
            # Mandatory label in the safe upper band.
            d.rounded_rectangle((64,V3_LABEL_TOP,944,V3_LABEL_TOP+50),radius=12,fill="#123a33")
            d.text((84,615),label,font=font(28,True),fill=mint)
            # Attacking third only: goal line at top, no centre circle/halfway line.
            px0,py0,px1,py1=V3_PITCH
            d.rounded_rectangle(V3_PITCH,radius=30,fill="#113c35")
            for stripe in range(6):
                if stripe%2==0: d.rectangle((px0+24,py0+24+stripe*117,px1-24,py0+24+(stripe+1)*117),fill="#15463d")
            lc="#519281"
            d.rectangle((88,720,920,1406),outline=lc,width=4)          # touchlines + goal line
            d.rectangle((220,720,788,960),outline=lc,width=4)          # penalty area
            d.rectangle((372,720,636,800),outline=lc,width=4)          # goal area
            d.ellipse((498,894,510,906),fill=lc)                       # penalty spot
            d.arc((394,790,614,1010),start=33,end=147,fill=lc,width=4) # penalty arc
            d.rectangle((444,700,564,720),outline=white,width=5)       # goal
            for x,y0 in defenders:
                d.ellipse((x-20,y0-20,x+20,y0+20),fill="#b1c4dc")
            if ring:
                rx,ry=ring_at
                d.ellipse((rx-46,ry-46,rx+46,ry+46),outline=mint,width=5)
            for x,y0,name in players:
                d.ellipse((x-29,y0-29,x+29,y0+29),fill="#ed4a67",outline=white,width=3)
                if name: d.text((x-40,y0+40),name,font=font(26,True),fill=white)
            overlay(d)
            d.text((104,1372),"ŞEMATİK / ÖLÇEKSİZ",font=font(24,True),fill="#c1d8d0")
            bottom=wrapped(d,f"{goal['player']}  •  {goal['minute']}. dakika  •  {date_label}",64,1458,36,880,bold=True)
            if bottom > V3_SAFE_BOTTOM:
                raise GoalError(f"{layout} text would fall under the Shorts interface")

        if layout in ("v3", "v4"):
            # (beat index, part, seconds); v4 splits beat 4 at the moment the ball reaches the net.
            scenes = []
            for i, beat in enumerate(beats):
                slot = beat["end"] - beat["start"]
                if layout == "v4" and i == spec["goal_beat"]:
                    at = spec["goal_at"]
                    scenes += [(i, "a", round(at-beat["start"], 3)), (i, "b", round(beat["end"]-at, 3))]
                else:
                    scenes.append((i, "", slot))
            names = []
            for n, (i, part, seconds) in enumerate(scenes):
                im=Image.new("RGB",(1080,1920),navy); d=ImageDraw.Draw(im)
                if layout == "v3":
                    draw_scene(d, i, beats[i], v3_scoreline(goal,i), 2 <= i <= 5, lambda dd, i=i: v3_overlay(dd, i))
                else:
                    g = spec["goal_beat"]
                    after = i > g or (i == g and part == "b")
                    lo, hi = spec["ring_beats"]
                    hold = spec.get("hold_goal_caption") and i == g and part == "a"
                    draw_scene(d, i, beats[i], scoreline(goal, after_goal=after, full_time=i >= 6, abbr=spec["abbr"]),
                               lo <= i <= hi, lambda dd, i=i, part=part: v4_overlay(dd, i, part),
                               players=spec["players"], defenders=spec["defenders"], ring_at=spec["ring"],
                               label=spec["source_label"], date_label=spec["date_label"],
                               caption=caption_before_goal_call(beats[i]["narration"]) if hold else None)
                name=f"scene{n:02d}.png"; im.save(folder/name,optimize=True); names.append(name)
                concat.extend([f"file '{name}'",f"duration {seconds}"])
                if n==0:
                    im.save(folder/"thumbnail.png",optimize=True)
        else:
            names = [f"scene{i:02d}.png" for i in range(len(beats))]
        for i, beat in enumerate(beats if layout == "v2" else []):
            im=Image.new("RGB",(1080,1920),navy); d=ImageDraw.Draw(im)
            d.rounded_rectangle((64,90,1016,148),radius=15,fill="#18352e")
            d.text((88,101),"VIRALTR  /  GOL HİKÂYELERİ",font=font(29,True),fill=mint)
            d.text((64,190),f"{i+1:02d}  /  {len(beats):02d}",font=font(30),fill=muted)
            y=wrapped(d,beat["screen_text"],64,255,76,945,bold=True)
            wrapped(d,beat.get("detail",""),64,y+30,36,940,color=muted)
            # Original schematic pitch, no photographs, logos, real tracking or footage.
            d.rounded_rectangle((64,700,1016,1430),radius=30,fill="#113c35")
            for stripe in range(6):
                if stripe%2==0: d.rectangle((88,724+stripe*113,992,724+(stripe+1)*113),fill="#15463d")
            lc="#519281"
            d.rectangle((104,740,976,1390),outline=lc,width=4)
            d.line((104,1065,976,1065),fill=lc,width=4)
            d.ellipse((422,947,658,1183),outline=lc,width=4)
            d.rectangle((310,740,770,920),outline=lc,width=4)
            d.rectangle((414,740,666,822),outline=lc,width=4)
            d.rectangle((470,718,610,740),outline=white,width=5)
            for x,py in ((330,970),(520,880),(745,960),(790,1180)):
                d.ellipse((x-20,py-20,x+20,py+20),fill="#b1c4dc")
            for x,py,label in ((250,1100,"ORTA"),(695,950,"MERT")):
                d.ellipse((x-29,py-29,x+29,py+29),fill="#ed4a67",outline=white,width=3)
                d.text((x-55,py+46),label,font=font(26,True),fill=white)
            if i in (2,3):
                d.line((695,920,570,785),fill=mint,width=6)
                d.polygon([(570,785),(574,826),(602,809)],fill=mint)
            d.text((102,1350),"ŞEMATİK / ÖLÇEKSİZ",font=font(25,True),fill="#c1d8d0")
            wrapped(d,f"{goal['player']}  •  {goal['minute']}. dakika",64,1495,41,950,bold=True)
            wrapped(d,"18 HAZİRAN 2024  /  TÜRKİYE–GÜRCİSTAN",64,1575,30,950,color=muted)
            d.text((64,1660),"TEMSİLİ CANLANDIRMA",font=font(35,True),fill=mint)
            d.text((64,1712),"Konumlar ve hareketler şematiktir.",font=font(29),fill=muted)
            d.text((64,1790),"Bilgi kaynakları: UEFA • TFF",font=font(28),fill=muted)
            progress=(i+1)/len(beats)
            d.rounded_rectangle((64,1855,1016,1863),radius=4,fill="#263c4d")
            d.rounded_rectangle((64,1855,64+int(952*progress),1863),radius=4,fill=mint)
            name=f"scene{i:02d}.png"; im.save(folder/name,optimize=True)
            concat.extend([f"file '{name}'",f"duration {beat['end']-beat['start']}"])
            if i==0:
                im.save(folder/"thumbnail.png",optimize=True)
        concat.append(f"file '{names[-1]}'")
        (folder/"scenes.txt").write_text("\n".join(concat)+"\n",encoding="utf-8")
        ball=Image.new("RGBA",(48,48),(0,0,0,0)); d=ImageDraw.Draw(ball)
        d.ellipse((3,3,45,45),fill=white,outline="#162733",width=3)
        d.regular_polygon((24,24,9),n_sides=5,fill="#243947")
        ball.save(folder/"ball.png")
        # Three illustrative segments: cross, clearance, volley. No claimed measured trajectory.
        x="if(lt(t,15),250+(t-10)*54,if(lt(t,18),520+(t-15)*58.3,695-(t-18)*31.25))-24"
        y="if(lt(t,15),1100-(t-10)*44,if(lt(t,18),880+(t-15)*23.333333,950-(t-18)*41.25))-24"
        window="between(t,10,22)"
        audio_rate=[]
        if layout == "v3":
            # cross 8-11 s (150,900)->(500,868); clearance 11-13 s ->(560,1050); volley 13-16 s ->(546,735); rests in net to 17 s.
            x=("if(lt(t,11),150+(t-8)*116.6667,if(lt(t,13),500+(t-11)*30,"
               "if(lt(t,16),560-(t-13)*4.6667,546)))-24")
            y=("if(lt(t,11),900-(t-8)*10.6667,if(lt(t,13),868+(t-11)*91,"
               "if(lt(t,16),1050-(t-13)*105,735)))-24")
            window="between(t,8,17)"
            audio_rate=["-ar","48000"]
        flash=""
        if layout == "v4":
            x, y = ball_expression(spec["ball"], 0), ball_expression(spec["ball"], 1)
            # Overlay ends exactly when the ball reaches the net; scene images then draw it resting there.
            window=f"between(t,{spec['ball_from']},{spec['goal_at']})"
            audio_rate=["-ar","48000"]
            flash=f",eq=brightness=0.22:enable='between(t,{spec['goal_at']},{spec['goal_at']+0.25})'"
        video=f"[0:v]fps=30,format=yuv420p[base];[base][1:v]overlay=x='{x}':y='{y}':enable='{window}':shortest=1{flash}[v];"
        if beat_wavs:
            audio_inputs=[arg for w,_ in beat_wavs for arg in ("-i",str(w))]
            slots="".join(f"[{k+2}:a]apad,atrim=0:{slot},asetpts=N/SR/TB[s{k}];" for k,(_,slot) in enumerate(beat_wavs))
            joined="".join(f"[s{k}]" for k in range(len(beat_wavs)))
            if layout == "v4":
                # Speech + generated pink-noise "crowd" (deterministic seed); crowd swells at the goal.
                crowd=(f"anoisesrc=d={duration}:c=pink:r=48000:a=0.5:seed=7,highpass=f=250,lowpass=f=1800,"
                       f"volume='{spec['crowd']}':eval=frame[crowd];")
                filters=(video+slots+crowd+f"{joined}concat=n={len(beat_wavs)}:v=0:a=1,aresample=48000[speech];"
                         f"[speech][crowd]amix=inputs=2:duration=first:normalize=0,"
                         f"{master_audio_chain(lra=11, duration=duration)}[a]")
            else:
                filters=(video+slots+f"{joined}concat=n={len(beat_wavs)}:v=0:a=1,"
                         f"{master_audio_chain(lra=9, duration=duration)}[a]")
        else:
            audio_inputs=["-i",str(wav)]
            filters=video+f"[2:a]loudnorm=I=-16:TP=-1.5:LRA=9,apad,atrim=0:{duration}[a]"
        local=folder/"pilot.mp4"
        subprocess.run([str(ffmpeg),"-hide_banner","-loglevel","error","-n","-threads","2","-filter_complex_threads","1",
                        "-f","concat","-safe","0","-i","scenes.txt","-loop","1","-i","ball.png",*audio_inputs,
                        "-filter_complex",filters,"-map","[v]","-map","[a]","-t",str(duration),
                        "-c:v","libx264","-threads","2","-preset","veryfast","-crf","23","-pix_fmt","yuv420p",
                        "-c:a","aac","-b:a","128k",*audio_rate,"-movflags","+faststart",str(local)],cwd=folder,
                       check=True,capture_output=True,text=True,timeout=600)
        report=probe_output(local,ffprobe)
        output.parent.mkdir(parents=True,exist_ok=True)
        # No overwrite; source kept pending user-approved cleanup.
        import os
        os.link(local, output)  # Same-volume link: no second MP4 allocation, no overwrite.
        report.update(output=str(output),working_folder=str(folder),
                      voice="Microsoft Tolga / tr-TR" + (" (SSML Aşama A)" if voice_style == "A" else ""),
                      narration_seconds=speech_seconds,external_media_used=False,route="original_graphics",layout=layout)
        (folder/"qc.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        return report


# "cards" layout (Lyra, GOAL-007): an original-graphics companion clip for a YouTube Shorts *Remix*.
# The real goal footage is NOT handled here: the channel owner adds it in the YouTube app with Remix -> Cut
# from the rights holder's official upload. This clip only carries original text cards, local synthetic
# commentary and generated crowd noise, so it never contains third-party media.
CARD_CROWD = "if(lt(t,0.5),0.9,if(lt(t,4),0.9-(t-0.5)*0.2,0.2))"  # continues the goal roar, then settles


def check_cards_storyboard(content: dict):
    beats = content["storyboard"]
    if not beats or beats[0]["start"] != 0:
        raise GoalError("cards storyboard must start at 0")
    if any(not b["end"] > b["start"] for b in beats):
        raise GoalError("cards storyboard beats need positive duration")
    check_storyboard(content, tuple(b["start"] for b in beats), content["duration_seconds"], "cards")
    for i, beat in enumerate(beats):
        if not isinstance(beat.get("score"), str) or not beat["score"].strip() or len(beat["score"]) > 22:
            raise GoalError(f"Beat {i+1} needs a short scoreline chip")
    label = content.get("card_label")
    if not isinstance(label, str) or not label.strip():
        raise GoalError("cards layout needs a card_label naming the real-footage source")


def render_cards(goal: dict, content: dict, *, managed_root: Path, output: Path, ffmpeg: Path, ffprobe: Path,
                 run_name: str, budget=Budget(), speech_shell: Path | None = None):
    production_gate(goal, "original_graphics")
    check_cards_storyboard(content)
    if content.get("goal_id") != goal["id"]:
        raise GoalError("cards content belongs to a different goal record")
    from PIL import Image, ImageDraw, ImageFont  # optional render dependency, imported after cheap checks
    if not run_name.isalnum():
        raise GoalError("Alphanumeric unique run name required")
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    duration = content["duration_seconds"]
    if not 20 <= duration <= 45:
        raise GoalError("Clip duration outside 20..45 seconds")
    beats = content["storyboard"]
    with reserve(managed_root, "temp", 64*1024**2, budget) as temp:
        folder = temp / run_name
        folder.mkdir(exist_ok=False)
        beat_wavs, speech_seconds = [], 0.0
        for i, beat in enumerate(beats):
            sub = folder / f"beat{i:02d}"
            sub.mkdir()
            wav, seconds = synthesize_windows(beat["narration"], sub, speech_shell)
            slot = beat["end"] - beat["start"]
            if seconds > slot - 0.1:
                raise GoalError(f"Beat {i+1} narration {seconds:.1f}s exceeds its {slot}s slot; retained for review")
            beat_wavs.append((wav, slot)); speech_seconds += seconds
        fonts = Path("C:/Windows/Fonts")
        def font(size, bold=False):
            return ImageFont.truetype(str(fonts/("arialbd.ttf" if bold else "arial.ttf")), size)
        navy, white, mint, muted = "#091724", "#f3f6fa", "#7df2c2", "#9eb0be"
        def lines_for(d, text, size, width, bold):
            f = font(size, bold); lines = []; line = ""
            for word in text.split():
                trial = (line + " " + word).strip()
                if d.textlength(trial, font=f) > width and line:
                    lines.append(line); line = word
                else:
                    line = trial
            if line: lines.append(line)
            return f, lines
        def centred(d, text, y, size, width, colour, bold):
            f, lines = lines_for(d, text, size, width, bold)
            for line in lines:
                d.text((540 - d.textlength(line, font=f)/2, y), line, font=f, fill=colour); y += int(size*1.22)
            return y
        concat = []
        for i, beat in enumerate(beats):
            im = Image.new("RGB", (1080, 1920), navy); d = ImageDraw.Draw(im)
            d.rounded_rectangle((64,90,640,148), radius=15, fill="#18352e")
            d.text((88,101), "VIRALTR  /  GOL HİKÂYELERİ", font=font(29,True), fill=mint)
            sf = font(30, True)
            if d.textlength(beat["score"], font=sf) > 336:
                raise GoalError(f"Beat {i+1} scoreline chip is too wide")
            d.rounded_rectangle((660,90,1016,148), radius=15, fill="#1d2e3d")
            d.text((838-d.textlength(beat["score"], font=sf)/2, 99), beat["score"], font=sf, fill=white)
            d.rounded_rectangle((64,168,1016,176), radius=4, fill="#263c4d")
            d.rounded_rectangle((64,168,64+int(952*(i+1)/len(beats)),176), radius=4, fill=mint)
            # Source/representation label in the safe upper band.
            d.rounded_rectangle((64,206,1016,306), radius=12, fill="#123a33")
            if centred(d, content["card_label"], 218, 28, 900, mint, True) > 300:
                raise GoalError("card_label is too long for the label band")
            if i == 0:  # short celebration accent right after the real goal clip, kept clear of card and text
                seed = 4242
                for _ in range(60):
                    seed = (seed*1103515245 + 12345) % 2**31; cx = 80 + seed % 920
                    seed = (seed*1103515245 + 12345) % 2**31
                    cy = (330 + seed % 200) if (seed >> 16) % 2 else (1320 + seed % 70)  # high bit: LCG low bits cycle
                    d.ellipse((cx-7,cy-7,cx+7,cy+7), fill=("#ed4a67", white, mint)[(seed >> 3) % 3])
            d.rounded_rectangle((90,560,990,1300), radius=36, fill="#0e2a33", outline=mint, width=4)
            _, title_lines = lines_for(d, beat["screen_text"], 84, 820, True)
            _, caption_lines = lines_for(d, beat["narration"], 38, 800, False)
            height = len(title_lines)*int(84*1.22) + 40 + len(caption_lines)*int(38*1.22)
            if height > 680:
                raise GoalError(f"Beat {i+1} text overflows its card")
            y = centred(d, beat["screen_text"], 560 + (740 - height)//2, 84, 820, white, True)
            centred(d, beat["narration"], y + 40, 38, 800, muted, False)
            footer = "  •  ".join(x for x in (goal["player"], goal["team"], content.get("date_label", "")) if x)
            if centred(d, footer, 1420, 36, 900, white, True) > V3_SAFE_BOTTOM:
                raise GoalError("cards text would fall under the Shorts interface")
            name = f"card{i:02d}.png"; im.save(folder/name, optimize=True)
            concat += [f"file '{name}'", f"duration {beat['end']-beat['start']}"]
            if i == 0:
                im.save(folder/"thumbnail.png", optimize=True)
        concat.append(f"file 'card{len(beats)-1:02d}.png'")
        (folder/"scenes.txt").write_text("\n".join(concat)+"\n", encoding="utf-8")
        audio_inputs = [arg for w,_ in beat_wavs for arg in ("-i", str(w))]
        slots = "".join(f"[{k+1}:a]apad,atrim=0:{slot},asetpts=N/SR/TB[s{k}];" for k,(_,slot) in enumerate(beat_wavs))
        joined = "".join(f"[s{k}]" for k in range(len(beat_wavs)))
        crowd = (f"anoisesrc=d={duration}:c=pink:r=48000:a=0.5:seed=7,highpass=f=250,lowpass=f=1800,"
                 f"volume='{CARD_CROWD}':eval=frame[crowd];")
        filters = ("[0:v]fps=30,format=yuv420p[v];" + slots + crowd +
                   f"{joined}concat=n={len(beat_wavs)}:v=0:a=1,aresample=48000[speech];"
                   f"[speech][crowd]amix=inputs=2:duration=first:normalize=0,"
                   f"{master_audio_chain(lra=11, duration=duration)}[a]")
        local = folder/"clip.mp4"
        subprocess.run([str(ffmpeg),"-hide_banner","-loglevel","error","-n","-threads","2","-filter_complex_threads","1",
                        "-f","concat","-safe","0","-i","scenes.txt",*audio_inputs,
                        "-filter_complex",filters,"-map","[v]","-map","[a]","-t",str(duration),
                        "-c:v","libx264","-threads","2","-preset","veryfast","-crf","23","-pix_fmt","yuv420p",
                        "-c:a","aac","-b:a","128k","-ar","48000","-movflags","+faststart",str(local)],
                       cwd=folder, check=True, capture_output=True, text=True, timeout=600)
        report = probe_output(local, ffprobe)
        output.parent.mkdir(parents=True, exist_ok=True)
        import os
        os.link(local, output)  # same-volume link: no second MP4 allocation, no overwrite
        report.update(output=str(output), working_folder=str(folder), voice="Microsoft Tolga / tr-TR",
                      narration_seconds=speech_seconds, external_media_used=False, route="original_graphics",
                      layout="cards")
        (folder/"qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        return report
