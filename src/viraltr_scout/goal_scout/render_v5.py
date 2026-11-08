"""v5 original-graphics goal animation (Lyra, GOAL-013).

Frame-by-frame Pillow render piped straight into FFmpeg (no PNG sequence on disk). A simple perspective camera
looks at the attacking third from behind; players, ball and camera move continuously. Everything shown is a
representative, schematic animation: positions, ball height and timings that the sources do not state are
estimates and are labelled as such on screen. Never downloads or embeds third-party media.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

from .model import GoalError, production_gate
from .render import check_storyboard, master_audio_chain, probe_output
from .storage import Budget, reserve
from .voice import STYLE_A, synthesize_ssml

W, H, FPS = 1080, 1920, 30
# Perspective: camera behind the attack, CAM_H metres high, CAM_Y metres from the goal line, focal length F px.
F, CAM_H, CAM_Y, HORIZON = 1050.0, 24.0, 55.0, 33.0
ANCHOR = (470.0, 930.0)           # screen point the camera focus is drawn at (left of centre: Shorts buttons)
SAFE_BOTTOM, SAFE_RIGHT = 1530, 900
TOKEN = 1.45   # players/ball drawn larger than scale for readability (schematic)  # Shorts UI: bottom fifth and the right-hand button column
GOAL_X, POST_L, POST_R, BAR_Z = 34.0, 30.34, 37.66, 2.44


# ---------- pure geometry (unit-tested) ----------
def project(x: float, y: float, z: float = 0.0):
    """World metres (x across 0..68, y = distance from goal line, z up) -> unzoomed screen px."""
    depth = CAM_Y - y
    if depth <= 1.0:
        raise GoalError("Point behind the camera")
    return (540.0 + F * (x - GOAL_X) / depth, HORIZON + F * (CAM_H - z) / depth)


def smooth(f: float) -> float:
    f = min(max(f, 0.0), 1.0)
    return f * f * (3 - 2 * f)


def keyframe(frames, t: float):
    """Smoothstep interpolation over [(t, (a, b, ...)), ...]; holds before the first and after the last."""
    if t <= frames[0][0]:
        return frames[0][1]
    for (t0, v0), (t1, v1) in zip(frames, frames[1:]):
        if t <= t1:
            f = smooth((t - t0) / (t1 - t0)) if t1 > t0 else 1.0
            return tuple(a + (b - a) * f for a, b in zip(v0, v1))
    return frames[-1][1]


def bezier(p0, c, p1, f: float):
    return tuple((1 - f) ** 2 * a + 2 * (1 - f) * f * b + f * f * d for a, b, d in zip(p0, c, p1))


def ball_at(segments, t: float):
    """Ball (x, y, z) at world time t. Segment: (t0, t1, kind, start_xy, end_xy, ctrl_xy|None, z_peak, z_end)."""
    pos = (*segments[0][3], 0.0)
    for t0, t1, kind, a, b, ctrl, zpk, zend in segments:
        if t < t0:
            return pos
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            if kind == "shot":
                f = 1 - (1 - f) ** 1.6          # fast off the boot, slowing slightly
                x, y = bezier(a, ctrl, b, f)
            else:
                x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            z = 4 * zpk * f * (1 - f) + zend * f
            return (x, y, z)
        pos = (*b, zend)
    return pos


def world_time(spec: dict, t: float):
    """(world time, segment name) for video time t: hook (slow strike), live, replay (slow-mo), outro (frozen)."""
    hook_end, replay, outro = spec["hook_end"], spec["replay"], spec["outro_at"]
    if t < hook_end:
        a, b = spec["hook_world"]
        return min(a + (b - a) * t / spec["hook_play"], b), "hook"
    if t < replay[0]:
        return t, "live"
    if t < outro:
        a, b = replay[2], replay[3]
        return a + (b - a) * min((t - replay[0]) / (replay[1] - replay[0]), 1.0), "replay"
    return spec["outro_world"], "outro"


def check_v5(content: dict, spec: dict):
    check_storyboard(content, spec["beats"], spec["duration"], "v5")
    ball = spec["ball"]
    for prev, cur in zip(ball, ball[1:]):
        if tuple(prev[4]) != tuple(cur[3]) or prev[1] > cur[0]:
            raise GoalError("Ball path must be continuous and in time order")
    for t0, t1, *_ in ball:
        if any(t0 < cut < t1 for cut in spec["hard_cuts"]):
            raise GoalError("A ball movement would be cut by a scene change")
    last = ball[-1]
    x, y = last[4]
    if last[2] != "shot" or last[1] != spec["goal_at"] or not (POST_L < x < POST_R and y < 0 and last[7] < BAR_Z):
        raise GoalError("The shot must end inside the goal at goal_at")
    beats, g = spec["beats"], spec["goal_beat"]
    ends = beats[1:] + (spec["duration"],)
    if not beats[g] < spec["goal_at"] < ends[g]:
        raise GoalError("The ball must reach the net inside the goal scene")
    if "TEMSİLİ" not in spec["label"] or not spec.get("estimated"):
        raise GoalError("v5 needs the representative-animation label and a list of estimated elements")
    hw = spec["hook_world"]
    if not (hw[0] <= last[0] and hw[1] == spec["goal_at"]):
        raise GoalError("Hook must replay the verified strike")


def split_goal_call(narration: str):
    """('pre-call text', 'call text') split at the first 'gol' word; call may be empty."""
    m = re.search(r"\bgol\b", narration, flags=re.IGNORECASE)
    if not m:
        return narration.strip(), ""
    return narration[:m.start()].strip(), narration[m.start():].strip()


def measure_loudness(path: Path, ffmpeg: Path) -> dict:
    """Integrated loudness (LUFS), LRA and true peak (dBTP) via FFmpeg ebur128."""
    done = subprocess.run([str(ffmpeg), "-hide_banner", "-nostats", "-i", str(path), "-filter_complex",
                           "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    tail = done.stderr[done.stderr.rfind("Summary:"):]
    def grab(label):
        m = re.search(label + r"\s*(-?[\d.]+|-inf)", tail)
        return None if not m or m.group(1) == "-inf" else float(m.group(1))
    return {"integrated_lufs": grab(r"I:"), "lra_lu": grab(r"LRA:"), "true_peak_dbtp": grab(r"Peak:")}


# ---------- Quaresma 2018 template ----------
# Verified (Milliyet, NTV, Karar, ESPN, HDN; GOAL-013 check): 77', 1-1 -> 2-1, final 3-1; Negredo's pass; received
# inside the penalty area on the right; outside of the right foot (trivela); far corner; FB keeper Carlos Kameni.
# NOT stated in sources (estimated, labelled): exact positions, distance, ball height, first-time strike, other
# players' movements. Outside-of-right-foot spin bends the ball to the right of its flight, so from the right it
# starts wide of the far post and curls back in (control point on the far-post side of the straight line).
QUARESMA_V5 = {
    "key": ("Ricardo Quaresma", "2018-02-25", "77"),
    "duration": 32, "beats": (0, 2, 6, 10, 14.5, 19, 23, 28), "goal_beat": 4, "goal_at": 16.4,
    "hard_cuts": (2, 23, 28), "hook_end": 2.0, "hook_play": 1.75, "hook_world": (14.9, 16.4),
    "replay": (23.0, 28.0, 14.6, 16.9), "outro_at": 28.0, "outro_world": 20.0,
    "label": "TEMSİLİ CANLANDIRMA  •  GERÇEK GÖRÜNTÜ DEĞİL",
    "estimated": ("oyuncu konumları", "mesafe", "top yüksekliği", "ilk dokunuş", "diğer oyuncuların hareketi"),
    "sources": "Kaynak: Milliyet, NTV, Karar, ESPN",
    "date_label": "25.02.2018", "minute_label": "77'",
    "teams": {"att": {"abbr": "BJK", "name": "BEŞİKTAŞ", "shirt": (24, 24, 26), "trim": (240, 240, 240), "ink": (255, 255, 255)},
              "def": {"abbr": "FB", "name": "FENERBAHÇE", "shirt": (247, 208, 34), "trim": (16, 40, 110), "ink": (16, 40, 110)},
              "gk": {"shirt": (120, 130, 145), "trim": (20, 24, 30)}},
    "accent": (255, 255, 255), "glow": (255, 214, 92),
    # (t0, t1, kind, start, end, ctrl, z_peak, z_end) in world metres / world seconds
    "ball": ((3.0, 4.4, "pass", (27.0, 30.0), (36.0, 24.0), None, 0.0, 0.0),
             (4.4, 13.8, "carry", (36.0, 24.0), (37.6, 21.2), None, 0.0, 0.0),
             (13.8, 15.2, "pass", (37.6, 21.2), (50.0, 14.6), None, 0.25, 0.0),
             (15.2, 16.4, "shot", (50.0, 14.6), (31.4, -0.4), (36.6, 10.4), 1.5, 1.1)),
    "players": {
        "QUARESMA": ("att", True, ((2.0, (46.5, 25.0)), (9.0, (48.5, 20.5)), (13.6, (50.4, 15.4)), (15.2, (50.4, 15.0)), (16.4, (49.4, 13.6)), (19.0, (48.0, 10.5)))),
        "NEGREDO": ("att", True, ((2.0, (35.0, 25.5)), (4.4, (36.0, 24.6)), (13.8, (37.4, 21.8)), (16.4, (36.0, 17.0)))),
        "": ("att", False, ((2.0, (27.0, 30.6)), (4.4, (28.0, 29.0)), (16.4, (30.0, 23.0)))),
        " ": ("att", False, ((2.0, (26.0, 20.0)), (14.0, (29.0, 13.0)), (16.4, (30.0, 9.0)))),
        "  ": ("att", False, ((2.0, (44.0, 22.0)), (14.0, (43.0, 15.0)), (16.4, (42.0, 10.0)))),
        "KAMENİ": ("gk", True, ((2.0, (34.0, 1.6)), (13.8, (36.0, 1.8)), (15.2, (36.6, 1.6)), (16.2, (33.0, 0.9)))),
        "   ": ("def", False, ((2.0, (46.0, 15.0)), (13.8, (47.5, 14.0)), (15.6, (48.8, 13.6)))),
        "    ": ("def", False, ((2.0, (40.0, 10.0)), (14.8, (41.0, 9.0)), (16.4, (40.0, 8.0)))),
        "     ": ("def", False, ((2.0, (30.0, 11.0)), (14.8, (31.0, 9.0)), (16.4, (31.6, 7.0)))),
        "      ": ("def", False, ((2.0, (36.0, 18.0)), (13.8, (38.6, 19.2)), (16.4, (39.0, 16.0)))),
        "       ": ("def", False, ((2.0, (24.0, 15.0)), (14.8, (26.0, 12.0)))),
    },
    "focus": "QUARESMA", "carrier": "NEGREDO",
    # Camera follows the smoothed ball; (video time, (zoom,)) and (video time, (pull toward goal,)).
    "zoom": ((0.0, (1.36,)), (1.9, (1.30,)), (2.0, (0.92,)), (10.0, (1.10,)), (14.5, (1.20,)), (16.4, (1.25,)),
             (19.0, (1.14,)), (22.99, (1.14,)), (23.0, (1.42,)), (28.0, (1.38,)), (28.01, (1.04,)), (32.0, (1.10,))),
    "goal_pull": ((0.0, (0.45,)), (2.0, (0.30,)), (13.8, (0.38,)), (16.4, (0.25,)), (19.0, (0.30,)),
                  (23.0, (0.40,)), (28.0, (0.20,)), (28.01, (0.35,))),
    "annotations": (("SAĞ AYAK DIŞI", 0.08), ("FALSO", 0.50), ("UZAK KÖŞE", 0.97)),
}
V5_SPECS = {QUARESMA_V5["key"]: QUARESMA_V5}


def v5_spec_for(goal: dict) -> dict:
    spec = V5_SPECS.get((goal["player"], goal["match_date"], goal["minute"]))
    if spec is None:
        raise GoalError("No reviewed v5 template for this goal")
    return spec


def player_at(spec, name, tw):
    return keyframe(spec["players"][name][2], tw)


# ---------- drawing ----------
class _Painter:
    def __init__(self, goal, content, spec):
        from PIL import ImageFont
        self.goal, self.content, self.spec = goal, content, spec
        fonts = Path("C:/Windows/Fonts")
        self._fonts, self._load = {}, lambda name, size: ImageFont.truetype(str(fonts / name), size)

    def font(self, size, weight="bold"):
        name = {"bold": "segoeuib.ttf", "regular": "segoeui.ttf", "black": "ariblk.ttf"}[weight]
        key = (name, size)
        if key not in self._fonts:
            self._fonts[key] = self._load(name, size)
        return self._fonts[key]

    # camera transform
    def cam(self, t):
        """Ball-following camera: focus = smoothed ball position pulled toward the goal; zoom from keyframes."""
        spec = self.spec
        zoom = keyframe(spec["zoom"], t)[0]
        tw, mode = world_time(spec, t)
        pts = [ball_at(spec["ball"], tw + k * 0.12) for k in range(-6, 7)]
        bx = sum(p[0] for p in pts) / len(pts)
        by = sum(p[1] for p in pts) / len(pts)
        if mode != "outro":  # keep the scorer in frame with the ball
            qx, qy = player_at(spec, spec["focus"], tw)
            bx, by = bx * 0.6 + qx * 0.4, by * 0.6 + qy * 0.4
        pull = keyframe(spec["goal_pull"], t)[0]
        fx, fy = bx + (GOAL_X - bx) * pull, by + (2.0 - by) * pull
        gt = spec["goal_at"]
        shake = 0.0
        if 0 <= t - gt < 0.45:
            shake = 7 * (1 - (t - gt) / 0.45) * math.sin((t - gt) * 70)
        cx, cy = project(fx, fy)
        return (cx, cy, zoom, shake)

    def to_screen(self, cam, x, y, z=0.0):
        cx, cy, zoom, shake = cam
        px, py = project(x, y, z)
        return (ANCHOR[0] + zoom * (px - cx) + shake, ANCHOR[1] + zoom * (py - cy))

    def scale(self, cam, y):
        return F / (CAM_Y - y) * cam[2]   # px per metre at depth y

    def wrap(self, d, text, size, width, weight="bold"):
        f = self.font(size, weight)
        lines, line = [], ""
        for word in text.split():
            trial = (line + " " + word).strip()
            if d.textlength(trial, font=f) > width and line:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + ([line] if line else []), f

    def frame(self, t):
        from PIL import Image, ImageDraw
        spec = self.spec
        tw, mode = world_time(spec, t)
        cam = self.cam(t)
        im = Image.new("RGB", (W, H), (8, 18, 28))
        d = ImageDraw.Draw(im)
        self.draw_stadium(d, cam)
        self.draw_pitch(d, cam)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        o = ImageDraw.Draw(ov)
        self.draw_goal_back(d, cam, tw)
        self.draw_trail(o, cam, tw, mode)
        if mode == "replay":
            self.draw_replay_notes(o, cam, tw)
        self.draw_people_and_ball(d, o, cam, tw, mode)
        self.draw_goal_front(d, cam)
        im = Image.alpha_composite(im.convert("RGBA"), ov)
        ui = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        u = ImageDraw.Draw(ui)
        self.draw_effects(u, cam, t, tw, mode)
        self.draw_ui(u, t, tw, mode)
        return Image.alpha_composite(im, ui).convert("RGB")

    def draw_stadium(self, d, cam):
        top = self.to_screen(cam, GOAL_X, -6)[1]
        for k in range(14):  # dark stand bands behind the goal, no crowd imagery
            y0 = top - 40 - k * 46 * cam[2]
            d.rectangle((0, y0 - 46 * cam[2], W, y0), fill=(14 + k % 2 * 6, 26 + k % 2 * 6, 40 + k % 2 * 8))

    def quad(self, d, cam, x0, x1, y0, y1, fill):
        pts = [self.to_screen(cam, x0, y0), self.to_screen(cam, x1, y0), self.to_screen(cam, x1, y1), self.to_screen(cam, x0, y1)]
        d.polygon(pts, fill=fill)

    def line(self, d, cam, pts, width=4, fill=(222, 236, 226)):
        sc = [self.to_screen(cam, *p) for p in pts]
        d.line(sc, fill=fill, width=max(2, int(width * cam[2])), joint="curve")

    def draw_pitch(self, d, cam):
        near = CAM_Y - 6.5
        self.quad(d, cam, -30, 98, -6, near, (24, 92, 52))
        y = 0.0
        k = 0
        while y < near:
            if k % 2 == 0:
                self.quad(d, cam, -30, 98, y, min(y + 5.5, near), (30, 104, 60))
            y += 5.5
            k += 1
        self.quad(d, cam, -30, 98, -6, 0, (20, 80, 46))
        self.line(d, cam, [(0, 0), (68, 0)])
        self.line(d, cam, [(0, 0), (0, near)])
        self.line(d, cam, [(68, 0), (68, near)])
        self.line(d, cam, [(13.84, 0), (13.84, 16.5), (54.16, 16.5), (54.16, 0)])
        self.line(d, cam, [(24.84, 0), (24.84, 5.5), (43.16, 5.5), (43.16, 0)])
        sx, sy = self.to_screen(cam, 34, 11)
        r = 0.22 * self.scale(cam, 11)
        d.ellipse((sx - r, sy - r * 0.6, sx + r, sy + r * 0.6), fill=(222, 236, 226))
        arc = [(34 + 9.15 * math.cos(a), 11 + 9.15 * math.sin(a)) for a in [math.radians(v) for v in range(37, 144, 4)]]
        self.line(d, cam, arc)

    def draw_goal_back(self, d, cam, tw):
        net = (205, 214, 222)
        bulge = 0.0
        gt = self.spec["goal_at"]
        if 0 <= tw - gt < 0.9:
            bulge = 1.2 * math.sin(math.pi * min((tw - gt) / 0.9, 1.0))
        hit = self.spec["ball"][-1][4]
        for i in range(13):  # back net verticals
            x = POST_L + (POST_R - POST_L) * i / 12
            push = bulge * max(0.0, 1 - abs(x - hit[0]) / 2.5)
            self.line(d, cam, [(x, -2.0 - push, 0), (x, -2.0 - push * 0.6, BAR_Z)], width=1.5, fill=net)
        for j in range(6):
            z = BAR_Z * j / 5
            pts = []
            for i in range(13):
                x = POST_L + (POST_R - POST_L) * i / 12
                pts.append((x, -2.0 - bulge * max(0.0, 1 - abs(x - hit[0]) / 2.5) * (1 - 0.4 * z / BAR_Z), z))
            self.line(d, cam, pts, width=1.5, fill=net)
        for x in (POST_L, POST_R):
            self.line(d, cam, [(x, 0, BAR_Z), (x, -2.0, BAR_Z), (x, -2.0, 0)], width=2, fill=net)

    def draw_goal_front(self, d, cam):
        self.line(d, cam, [(POST_L, 0, 0), (POST_L, 0, BAR_Z), (POST_R, 0, BAR_Z), (POST_R, 0, 0)], width=7, fill=(250, 250, 250))

    def draw_trail(self, o, cam, tw, mode):
        segs = self.spec["ball"]
        shot = segs[-1]
        if mode == "outro":
            return
        t0 = max(shot[0], tw - (1.4 if mode == "replay" else 0.55))
        if tw <= shot[0]:
            return
        tend = min(tw, shot[1] + 0.001)
        n = 26
        pts = [ball_at(segs, t0 + (tend - t0) * k / n) for k in range(n + 1)]
        sc = [self.to_screen(cam, *p) for p in pts]
        acc = self.spec["glow"]
        for k in range(n):
            a = int(40 + 200 * (k + 1) / n)
            w = int((4 + 12 * (k + 1) / n) * cam[2])
            o.line((sc[k], sc[k + 1]), fill=(*acc, a), width=w)

    def draw_replay_notes(self, o, cam, tw):
        shot = self.spec["ball"][-1]
        full = [self.to_screen(cam, *ball_at(self.spec["ball"], shot[0] + (shot[1] - shot[0]) * k / 40)) for k in range(41)]
        for k in range(0, 40, 2):
            o.line((full[k], full[k + 1]), fill=(255, 255, 255, 150), width=4)
        progress = (tw - shot[0]) / (shot[1] - shot[0])
        f = self.font(30)
        for n, (text, at) in enumerate(self.spec["annotations"]):
            if progress < at - 0.02:
                continue
            x, y = full[min(int(at * 40), 40)]
            tx, ty = x + (-30 if n else -300), y + (70 if n % 2 else -130)
            tx = min(max(tx, 40), SAFE_RIGHT - 20 - o.textlength(text, font=f) - 32)
            o.line(((x, y), (tx + 20, ty + 52)), fill=(255, 255, 255, 220), width=3)
            o.rounded_rectangle((tx, ty, tx + o.textlength(text, font=f) + 32, ty + 52), radius=12, fill=(10, 14, 20, 225),
                                outline=(*self.spec["glow"], 255), width=3)
            o.text((tx + 16, ty + 6), text, font=f, fill=(255, 255, 255, 255))

    def draw_people_and_ball(self, d, o, cam, tw, mode):
        spec, teams = self.spec, self.spec["teams"]
        items = []
        for name, (side, labelled, frames) in spec["players"].items():
            x, y = keyframe(frames, tw)
            items.append((y, "p", name, side, labelled, x))
        bx, by, bz = ball_at(spec["ball"], tw)
        items.append((by, "b", None, None, None, bx))
        for y, kind, name, side, labelled, x in sorted(items, key=lambda it: it[0]):  # far (small y) first
            s = self.scale(cam, y) * TOKEN
            gx, gy = self.to_screen(cam, x, y)
            if kind == "b":
                r = max(9.0, 0.36 * s)
                d.ellipse((gx - r * 1.1, gy - r * 0.35, gx + r * 1.1, gy + r * 0.35), fill=(16, 60, 34))
                px, py = self.to_screen(cam, bx, by, bz + 0.36)
                d.ellipse((px - r, py - r, px + r, py + r), fill=(250, 250, 250), outline=(20, 30, 40), width=max(2, int(r / 6)))
                d.regular_polygon((px, py, r * 0.42), n_sides=5, fill=(40, 52, 64))
                continue
            kit = teams[side]
            if name == spec["focus"] and mode != "outro":
                rr = 1.6 * s
                o.ellipse((gx - rr, gy - rr * 0.38, gx + rr, gy + rr * 0.38), outline=(*spec["glow"], 230), width=max(3, int(s * 0.12)))
            d.ellipse((gx - 0.85 * s, gy - 0.3 * s, gx + 0.85 * s, gy + 0.3 * s), fill=(14, 56, 32))
            bw = 0.46 * s
            top = self.to_screen(cam, x, y, 1.62)[1]
            d.rounded_rectangle((gx - bw, top, gx + bw, gy - 0.12 * s), radius=int(bw * 0.7), fill=kit["shirt"],
                                outline=kit["trim"], width=max(2, int(s * 0.09)))
            hy = self.to_screen(cam, x, y, 1.9)[1]
            hr = 0.24 * s
            d.ellipse((gx - hr, hy - hr, gx + hr, hy + hr), fill=(205, 212, 220), outline=kit["trim"], width=max(1, int(s * 0.05)))
            if labelled and name.strip() and mode != "outro" and (mode != "replay" or name == spec["focus"]):
                f = self.font(max(22, min(34, int(s * 0.62))))
                tw_ = d.textlength(name, font=f)
                ly = hy - hr - 52
                fill = kit["shirt"] if side != "gk" else (40, 46, 56)
                ink = kit.get("ink", (255, 255, 255)) if side != "gk" else (255, 255, 255)
                d.rounded_rectangle((gx - tw_ / 2 - 14, ly, gx + tw_ / 2 + 14, ly + 42), radius=10, fill=fill,
                                    outline=kit["trim"], width=2)
                d.text((gx - tw_ / 2, ly + 2), name, font=f, fill=ink)

    def draw_effects(self, u, cam, t, tw, mode):
        spec = self.spec
        gt = spec["goal_at"]
        # Goal flash + radial burst in the scoring team's colours (live and hook).
        if mode in ("live", "hook") and 0 <= tw - gt < 0.5:
            k = 1 - (tw - gt) / 0.5
            if tw - gt < 0.2:  # short, warm flash (GOAL-012 QC: the old grey flash was harsh)
                u.rectangle((0, 0, W, H), fill=(*spec["glow"], int(70 * (1 - (tw - gt) / 0.2))))
            nx, ny = self.to_screen(cam, *spec["ball"][-1][4], 1.0)
            for i in range(18):
                ang = i * math.pi / 9 + 0.2
                r0, r1 = 60 + 300 * (1 - k), 160 + 520 * (1 - k)
                col = (255, 255, 255, int(220 * k)) if i % 2 else (20, 20, 22, int(220 * k))
                u.line(((nx + r0 * math.cos(ang), ny + r0 * math.sin(ang)), (nx + r1 * math.cos(ang), ny + r1 * math.sin(ang))),
                       fill=col, width=10)
        # Scene transitions: white blink into the live action, diagonal wipe into the replay, dim into the outro.
        if 2.0 <= t < 2.18:
            u.rectangle((0, 0, W, H), fill=(255, 255, 255, int(255 * (1 - (t - 2.0) / 0.18))))
        r0 = spec["replay"][0]
        if r0 - 0.2 <= t < r0 + 0.25:
            p = (t - (r0 - 0.2)) / 0.45
            x = -600 + p * 2400
            u.polygon([(x, 0), (x + 420, 0), (x - 280, H), (x - 700, H)], fill=(20, 20, 22, 245))
            u.polygon([(x + 420, 0), (x + 470, 0), (x - 230, H), (x - 280, H)], fill=(255, 255, 255, 245))
        if mode == "outro":
            a = min((t - spec["outro_at"]) / 0.4, 1.0)
            u.rectangle((0, 0, W, H), fill=(6, 12, 20, int(185 * a)))
        # Celebration confetti (scoring team colours), deterministic.
        if mode == "live" and gt + 2.6 <= t < spec["replay"][0]:
            seed = 977
            for i in range(90):
                seed = (seed * 1103515245 + 12345) % 2 ** 31
                x0 = seed % W
                seed = (seed * 1103515245 + 12345) % 2 ** 31
                speed = 260 + seed % 300
                y0 = -60 + ((t - gt - 2.6) * speed + (seed >> 8) % 1500) % 1700
                col = (255, 255, 255, 235) if (seed >> 16) % 2 else (22, 22, 24, 235)
                u.rectangle((x0, y0, x0 + 12, y0 + 22), fill=col, outline=(120, 120, 120, 200))

    def score_text(self, t, tw, mode):
        g = self.goal
        if mode == "outro":
            return g["final_score"].replace("-", " - "), "MS"
        if mode == "hook":
            return None, None
        after = tw >= self.spec["goal_at"] or mode == "replay"
        return (g["score_after"] if after else g["score_before"]).replace("-", " - "), self.spec["minute_label"]

    def draw_ui(self, u, t, tw, mode):
        spec, teams = self.spec, self.spec["teams"]
        beats = self.content["storyboard"]
        i = max(k for k, b in enumerate(beats) if b["start"] <= t + 1e-9)
        beat = beats[i]
        # Score bug (top band; never under the Shorts UI).
        score, clock = self.score_text(t, tw, mode)
        if score:
            f = self.font(40)
            u.rounded_rectangle((60, 70, 250, 140), radius=14, fill=(*teams["att"]["shirt"], 255), outline=(*teams["att"]["trim"], 255), width=3)
            u.text((155 - u.textlength(teams["att"]["abbr"], font=f) / 2, 78), teams["att"]["abbr"], font=f, fill=(255, 255, 255, 255))
            u.rounded_rectangle((262, 70, 470, 140), radius=14, fill=(250, 250, 250, 255))
            pulse = 0
            if mode == "live" and 0 <= tw - spec["goal_at"] < 0.8:
                pulse = int(6 * math.sin((tw - spec["goal_at"]) / 0.8 * math.pi))
            fs = self.font(44 + pulse)
            u.text((366 - u.textlength(score, font=fs) / 2, 74 - pulse // 2), score, font=fs, fill=(10, 14, 20, 255))
            u.rounded_rectangle((482, 70, 672, 140), radius=14, fill=(*teams["def"]["shirt"], 255), outline=(*teams["def"]["trim"], 255), width=3)
            u.text((577 - u.textlength(teams["def"]["abbr"], font=f) / 2, 78), teams["def"]["abbr"], font=f, fill=(*teams["def"]["ink"], 255))
            u.rounded_rectangle((684, 70, 820, 140), radius=14, fill=(16, 24, 34, 235))
            u.text((752 - u.textlength(clock, font=f) / 2, 78), clock, font=f, fill=(255, 255, 255, 255))
        # Mandatory representative-animation label.
        lf = self.font(26)
        u.rounded_rectangle((60, 156, 76 + u.textlength(spec["label"], font=lf) + 16, 200), radius=12, fill=(10, 14, 20, 210))
        u.text((76, 160), spec["label"], font=lf, fill=(*spec["glow"], 255))
        if mode == "replay":
            u.rounded_rectangle((60, 214, 260, 262), radius=12, fill=(250, 250, 250, 240))
            u.text((80, 216), "TEKRAR", font=self.font(32), fill=(10, 14, 20, 255))
        # Headline with a short slide-up/fade entrance.
        age = t - beat["start"]
        k = smooth(age / 0.28)
        lines, hf = self.wrap(u, beat["screen_text"], 84, 900, "black")
        y = 282 + int(40 * (1 - k))
        for ln in lines:
            u.text((62, y + 4), ln, font=hf, fill=(0, 0, 0, int(170 * k)))
            u.text((60, y), ln, font=hf, fill=(255, 255, 255, int(255 * k)))
            y += 100
        if y > 640:
            raise GoalError(f"Beat {i + 1} headline is too long")
        # GOL! scale-in exactly when the ball reaches the net.
        if mode in ("live", "hook") and spec["goal_at"] <= tw and t < spec["beats"][spec["goal_beat"] + 1]:
            age = tw - spec["goal_at"] if mode == "live" else t - spec["hook_play"]
            s = 1.0 + 0.9 * max(0.0, 1 - age / 0.22)
            gf = self.font(int(170 * s), "black")
            txt = "GOL!"
            gx = 540 - u.textlength(txt, font=gf) / 2
            u.text((gx + 6, 700 + 6), txt, font=gf, fill=(0, 0, 0, 200))
            u.text((gx, 700), txt, font=gf, fill=(255, 255, 255, 255), stroke_width=6, stroke_fill=(20, 20, 22, 255))
        # Outro card.
        if mode == "outro":
            a = int(255 * smooth((t - spec["outro_at"]) / 0.5))
            u.rounded_rectangle((60, 700, 1020, 1200), radius=32, fill=(14, 20, 30, min(a, 245)), outline=(*spec["glow"], a), width=4)
            f1, f2 = self.font(44), self.font(64, "black")
            u.text((100, 730), "MAÇ SONU", font=f1, fill=(*spec["glow"], a))
            line = f"{teams['att']['name']} {self.goal['final_score']} {teams['def']['name']}"
            fit = f2
            if u.textlength(line, font=fit) > 860:
                fit = self.font(52, "black")
            u.text((100, 800), line, font=fit, fill=(255, 255, 255, a))
            yy = 900
            for ln in self.content.get("outro_lines", []):
                lines_, f3 = self.wrap(u, ln, 40, 860)
                for l2 in lines_:
                    u.text((100, yy), l2, font=f3, fill=(225, 232, 240, a))
                    yy += 54
            u.text((100, 1130), spec["sources"], font=self.font(28, "regular"), fill=(170, 182, 196, a))
        # Caption box (narration), shown before the goal call only until the ball is in the net.
        text = beat["narration"]
        if i == spec["goal_beat"] and tw < spec["goal_at"] and mode == "live":
            text = split_goal_call(text)[0] or text
        if mode == "hook":
            text = beat["narration"]
        lines, cf = self.wrap(u, text, 46, 780)
        box_h = 34 + 60 * len(lines)
        top = 1478 - box_h
        u.rounded_rectangle((60, top, 860, 1478), radius=22, fill=(8, 12, 18, 215))
        u.rectangle((60, top + 18, 68, 1478 - 18), fill=(*spec["glow"], 255))
        yy = top + 16
        for ln in lines:
            u.text((92, yy), ln, font=cf, fill=(255, 255, 255, 255))
            yy += 60
        if yy > SAFE_BOTTOM:
            raise GoalError("Caption would fall under the Shorts interface")
        # Estimation note + player line just above the caption.
        note = "Konumlar, mesafe ve top yüksekliği tahminidir  •  ölçeksiz"
        u.text((62, top - 44), note, font=self.font(24, "regular"), fill=(220, 228, 236, 230))
        foot = f"{self.goal['player']}  •  {spec['minute_label']}  •  {spec['date_label']}"
        u.text((62, top - 84), foot, font=self.font(30), fill=(255, 255, 255, 240))
        # Progress bar.
        u.rounded_rectangle((60, 40, 1020, 48), radius=4, fill=(255, 255, 255, 60))
        u.rounded_rectangle((60, 40, 60 + int(960 * t / spec["duration"]), 48), radius=4, fill=(*spec["glow"], 255))


def audio_clips(content: dict, spec: dict):
    """[(start_seconds, text, slot_end)]: each beat at its start; the goal beat's call starts exactly at goal_at."""
    beats = content["storyboard"]
    clips = []
    for i, b in enumerate(beats):
        if i == spec["goal_beat"]:
            pre, call = split_goal_call(b["narration"])
            if pre:
                clips.append((b["start"], pre, spec["goal_at"]))
            if call:
                clips.append((spec["goal_at"], call, b["end"]))
        else:
            clips.append((b["start"], b["narration"], b["end"]))
    return clips


def render_v5(goal: dict, content: dict, *, managed_root: Path, output: Path, ffmpeg: Path, ffprobe: Path,
              run_name: str, budget=Budget(), speech_shell: Path | None = None, style: dict = STYLE_A, frames=None):
    production_gate(goal, "original_graphics")
    spec = v5_spec_for(goal)
    check_v5(content, spec)
    if not run_name.isalnum():
        raise GoalError("Alphanumeric unique run name required")
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    duration = spec["duration"]
    painter = _Painter(goal, content, spec)
    with reserve(managed_root, "temp", 64 * 1024 ** 2, budget) as temp:
        folder = temp / run_name
        folder.mkdir(exist_ok=False)
        clips = []
        for n, (start, text, end) in enumerate(audio_clips(content, spec)):
            sub = folder / f"clip{n:02d}"
            sub.mkdir()
            wav, seconds = synthesize_ssml(text, sub, speech_shell, style)
            if start + seconds > end - 0.05:
                raise GoalError(f"Narration '{text[:30]}' ({seconds:.2f}s) does not fit before {end}s; retained for review")
            clips.append((start, wav, seconds))
        gt = spec["goal_at"]
        kicks = [spec["ball"][-1][0], spec["hook_play"] * (spec["ball"][-1][0] - spec["hook_world"][0]) /
                 (spec["hook_world"][1] - spec["hook_world"][0])]
        r = spec["replay"]
        kicks.append(r[0] + (spec["ball"][-1][0] - r[2]) / (r[3] - r[2]) * (r[1] - r[0]))
        crowd = (f"if(lt(t,{gt - 0.1}),0.16,if(lt(t,{gt + 0.3}),0.16+(t-{gt - 0.1})*1.8,"
                 f"if(lt(t,{gt + 3.6}),0.88,if(lt(t,{r[0]}),0.88-(t-{gt + 3.6})*0.25,0.13))))")
        inputs = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-framerate", str(FPS), "-i", "pipe:0"]
        for _, wav, _ in clips:
            inputs += ["-i", str(wav)]
        parts = []
        for k, (start, _, _) in enumerate(clips):
            ms = int(round(start * 1000))
            parts.append(f"[{k + 1}:a]aresample=48000,adelay={ms}|{ms},apad,atrim=0:{duration}[c{k}]")
        n = len(clips)
        parts.append(f"anoisesrc=d={duration}:c=pink:r=48000:a=0.5:seed=11,highpass=f=250,lowpass=f=1800,"
                     f"volume='{crowd}':eval=frame[crowd]")
        for k, at in enumerate(kicks):
            ms = int(round(at * 1000))
            parts.append(f"aevalsrc=exprs='0.9*sin(2*PI*68*t)*exp(-t*22)':s=48000:d=0.35,adelay={ms},apad,atrim=0:{duration}[k{k}]")
        mix = "".join(f"[c{k}]" for k in range(n)) + "[crowd]" + "".join(f"[k{k}]" for k in range(len(kicks)))
        parts.append(f"{mix}amix=inputs={n + 1 + len(kicks)}:duration=longest:normalize=0,"
                     f"{master_audio_chain(lra=11, duration=duration)}[a]")
        local = folder / "pilot.mp4"
        log = (folder / "ffmpeg.log").open("w", encoding="utf-8")
        cmd = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-n", *inputs, "-filter_complex", ";".join(parts),
               "-map", "0:v", "-map", "[a]", "-t", str(duration), "-c:v", "libx264", "-preset", "medium", "-crf", "20",
               "-pix_fmt", "yuv420p", "-threads", "2", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
               "-movflags", "+faststart", str(local)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log, cwd=folder)
        thumb_at = gt + 0.05
        try:
            total = duration * FPS if frames is None else frames
            for fi in range(total):
                t = fi / FPS
                im = painter.frame(t)
                if abs(t - thumb_at) < 0.5 / FPS:
                    im.save(folder / "thumbnail.png", optimize=True)
                proc.stdin.write(im.tobytes())
            proc.stdin.close()
            code = proc.wait(timeout=900)
        finally:
            log.close()
            if proc.poll() is None:
                proc.kill()
        if code != 0:
            raise GoalError("FFmpeg failed; see ffmpeg.log in the working folder")
        report = probe_output(local, ffprobe)
        report.update(measure_loudness(local, ffmpeg))
        output.parent.mkdir(parents=True, exist_ok=True)
        import os
        os.link(local, output)  # same-volume link, no overwrite
        report.update(output=str(output), working_folder=str(folder), voice="Microsoft Tolga / tr-TR (SSML Aşama A)",
                      speech_clips=[{"start": s, "seconds": round(sec, 2)} for s, _, sec in clips],
                      external_media_used=False, route="original_graphics", layout="v5",
                      estimated_elements=list(spec["estimated"]))
        (folder / "qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return report


def preview_frames(goal: dict, content: dict, times, out_dir: Path):
    """Write still frames for review (contact sheets); no audio, no FFmpeg."""
    spec = v5_spec_for(goal)
    check_v5(content, spec)
    painter = _Painter(goal, content, spec)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for t in times:
        p = out_dir / f"t{t:05.2f}.png"
        painter.frame(t).save(p)
        paths.append(p)
    return paths
