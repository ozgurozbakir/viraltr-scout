from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .production_models import EditPlan


class FFmpegVerticalRenderer:
    """Creates a narration-led vertical draft from licensed source beats."""

    def __init__(
        self,
        *,
        width: int = 720,
        height: int = 1280,
        fps: int = 30,
        preset: str = "veryfast",
        crf: int = 23,
    ):
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.preset = preset
        self.crf = int(crf)

    def render(
        self,
        *,
        source_video: Path,
        narration_audio: Path,
        plan: EditPlan,
        output_path: Path,
    ) -> Path:
        _require("ffmpeg")
        if not source_video.exists():
            raise FileNotFoundError(source_video)
        if not narration_audio.exists():
            raise FileNotFoundError(narration_audio)
        if not plan.beats:
            raise ValueError("Edit plan has no visual beats.")

        chains: list[str] = []
        labels: list[str] = []
        for index, beat in enumerate(plan.beats):
            label = f"v{index}"
            labels.append(f"[{label}]")
            chains.append(
                f"[0:v]trim=start={beat.source_start:.3f}:end={beat.source_end:.3f},"
                "setpts=PTS-STARTPTS,"
                f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,"
                f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2:color=black,"
                f"fps={self.fps},format=yuv420p[{label}]"
            )

        chains.append(
            "".join(labels)
            + f"concat=n={len(labels)}:v=1:a=0[vc]"
        )
        # Keep the last frame available if narration runs longer than the selected visuals.
        chains.append("[vc]tpad=stop_mode=clone:stop_duration=120[vout]")
        filter_complex = ";".join(chains)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source_video),
            "-i",
            str(narration_audio),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            self.preset,
            "-crf",
            str(self.crf),
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        subprocess.run(command, check=True)
        if not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError("FFmpeg did not produce the expected draft video.")
        return output_path

    def extract_thumbnail(
        self,
        *,
        source_video: Path,
        timestamp: float,
        output_path: Path,
    ) -> Path:
        _require("ffmpeg")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        vf = (
            f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,"
            f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2:color=black"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{max(0.0, timestamp):.3f}",
                "-i",
                str(source_video),
                "-frames:v",
                "1",
                "-vf",
                vf,
                "-q:v",
                "2",
                str(output_path),
            ],
            check=True,
        )
        if not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError("FFmpeg did not produce the expected thumbnail frame.")
        return output_path


def _require(name: str) -> None:
    if shutil.which(name) is None:
        raise RuntimeError(f"{name} is required for rendering but was not found in PATH.")
