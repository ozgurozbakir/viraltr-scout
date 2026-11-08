"""Free speech improvements for the local Windows voice (GOAL-013, Aşama A).

The narration text stays plain data (it is also the on-screen caption). A fixed, deterministic builder turns
it into SSML: faster base tempo, real pauses at "..." and a louder, higher goal call. Text is XML-escaped, so
narration can never inject markup. No network, no paid service.
"""
from __future__ import annotations

import os
import re
import subprocess
import wave
from pathlib import Path
from xml.sax.saxutils import escape

from .model import GoalError

# Aşama A defaults, chosen from local Tolga measurements (GOAL-013): rate +12 % brings ~1.65 words/s to ~1.9.
STYLE_A = {"rate": "+12%", "pause_ms": 380, "call_pitch": "+15%", "call_volume": "+40%", "call_rate": "+10%"}

_PAUSE = re.compile(r"\s*(?:\.\.\.|…)\s*")
# Only an exclaimed call ("Gol, gol, gol!", "Ne gol!") is emphasised: not "golü", "golcü" or "en güzel gol hangisi".
_CALL = re.compile(r"\b(gol(?:,\s*gol)*!)", re.IGNORECASE)


def narration_ssml(text: str, style: dict = STYLE_A) -> str:
    """Plain narration -> SSML. '...' becomes a pause; 'Gol, gol, gol!' becomes the emphasised call."""
    if not isinstance(text, str) or not text.strip():
        raise GoalError("Narration text required")
    parts = []
    for n, chunk in enumerate(_PAUSE.split(text.strip())):
        if n:
            parts.append(f'<break time="{int(style["pause_ms"])}ms"/>')
        pieces = _CALL.split(chunk)
        for k, piece in enumerate(pieces):
            if not piece:
                continue
            if k % 2:  # captured goal call
                parts.append(f'<prosody pitch="{style["call_pitch"]}" volume="{style["call_volume"]}" '
                             f'rate="{style["call_rate"]}">{escape(piece)}</prosody>')
            else:
                parts.append(escape(piece))
    body = " ".join(p.strip() for p in parts if p.strip())
    return ('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="tr-TR">'
            f'<prosody rate="{style["rate"]}">{body}</prosody></speak>')


SPEECH_CODE = '''$SsmlPath=$env:VIRALTR_SPEECH_SSML
$WavePath=$env:VIRALTR_SPEECH_WAVE
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$voice=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  $voice.SelectVoice('Microsoft Tolga')
  $voice.Rate=0
  $voice.SetOutputToWaveFile($WavePath)
  $voice.SpeakSsml([System.IO.File]::ReadAllText($SsmlPath,[System.Text.Encoding]::UTF8))
} finally { $voice.Dispose() }
'''


def synthesize_ssml(narration: str, folder: Path, speech_shell: Path | None = None, style: dict = STYLE_A):
    """Aşama A synthesis: same local Tolga voice, SSML tempo/pauses/goal call. Returns (wav, seconds)."""
    import shutil
    executable = str(speech_shell) if speech_shell else (shutil.which("pwsh") or shutil.which("powershell"))
    if not executable:
        raise GoalError("Local PowerShell speech host missing")
    ssml, text, wav = folder / "narration.ssml", folder / "narration.txt", folder / "narration.wav"
    for target in (ssml, text, wav):
        if target.exists():
            raise FileExistsError(target)
    text.write_text(narration, encoding="utf-8")
    ssml.write_text(narration_ssml(narration, style), encoding="utf-8")
    env = os.environ.copy()
    env.update(VIRALTR_SPEECH_SSML=str(ssml), VIRALTR_SPEECH_WAVE=str(wav))
    # Fixed code, file paths via environment, narration remains escaped data. No execution-policy change.
    subprocess.run([executable, "-NoProfile", "-Command", SPEECH_CODE], check=True,
                   capture_output=True, text=True, timeout=120, env=env)
    with wave.open(str(wav)) as audio:
        return wav, audio.getnframes() / audio.getframerate()
