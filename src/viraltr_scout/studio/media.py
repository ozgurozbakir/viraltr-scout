from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .models import SceneSegment


_PTS_RE = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")


class YtDlpDownloader:
    def download(self, source_url: str, output_dir: Path) -> Path:
        if importlib.util.find_spec("yt_dlp") is None:
            raise RuntimeError(
                'Studio media intake needs the optional "studio" dependencies: '
                'pip install -e ".[studio]"'
            )
        output_dir.mkdir(parents=True, exist_ok=True)
        template = str(output_dir / "%(title).120B-%(id)s.%(ext)s")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "yt_dlp",
                "--no-playlist",
                "--restrict-filenames",
                "--quiet",
                "--no-warnings",
                "--print",
                "after_move:filepath",
                "-o",
                template,
                "--",
                source_url,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if not lines:
            raise RuntimeError("Media intake completed without returning a local path.")
        path = Path(lines[-1])
        if not path.exists():
            raise RuntimeError(f"Expected media path does not exist: {path}")
        return path


class FFmpegAudioExtractor:
    def extract(self, video_path: Path, output_path: Path) -> Path:
        _require_command("ffmpeg")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(output_path),
            ],
            check=True,
        )
        if not output_path.exists():
            raise RuntimeError("FFmpeg did not create the expected audio file.")
        return output_path


class FFmpegSceneDetector:
    def __init__(self, *, threshold: float = 0.35, min_scene_seconds: float = 1.5):
        self.threshold = threshold
        self.min_scene_seconds = min_scene_seconds

    def duration(self, video_path: Path) -> float:
        _require_command("ffprobe")
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return max(0.0, float(result.stdout.strip()))

    def detect(self, video_path: Path) -> list[SceneSegment]:
        _require_command("ffmpeg")
        duration = self.duration(video_path)
        if duration <= 0:
            return []

        filter_expr = f"select='gt(scene,{self.threshold})',showinfo"
        result = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-i",
                str(video_path),
                "-vf",
                filter_expr,
                "-an",
                "-f",
                "null",
                "-",
            ],
            check=False,
            capture_output=True,
            text=True,
        )

        cuts: list[float] = []
        for match in _PTS_RE.finditer(result.stderr):
            value = float(match.group(1))
            if 0 < value < duration:
                cuts.append(value)

        boundaries = [0.0]
        for cut in sorted(set(cuts)):
            if cut - boundaries[-1] >= self.min_scene_seconds:
                boundaries.append(cut)
        if duration - boundaries[-1] < self.min_scene_seconds and len(boundaries) > 1:
            boundaries.pop()
        boundaries.append(duration)

        return [
            SceneSegment(start=round(start, 3), end=round(end, 3))
            for start, end in zip(boundaries, boundaries[1:])
            if end > start
        ]


def _require_command(name: str) -> None:
    if shutil.which(name) is None:
        raise RuntimeError(
            f"{name} is required for Studio media processing but was not found in PATH."
        )
