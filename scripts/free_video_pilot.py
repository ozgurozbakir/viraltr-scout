"""Local synthetic-media smoke test; never calls paid providers or publishes.

Run from an installed checkout: python scripts/free_video_pilot.py --output-dir PATH
Source picture and test tone are generated locally; no campaign assets are used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from viraltr_scout.studio.production_models import EditBeat, EditPlan
from viraltr_scout.studio.render import FFmpegVerticalRenderer


def run(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    source, audio = out / 'synthetic-source.mp4', out / 'test-tone.wav'
    run('ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
        'testsrc2=size=640x360:rate=30:duration=12', '-c:v', 'libx264',
        '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(source))
    run('ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
        'sine=frequency=440:sample_rate=48000:duration=12', '-af', 'volume=0.03',
        str(audio))
    # Three cuts with deliberately reordered beats exercise the existing renderer.
    plan = EditPlan(title_tr='ViralTR ücretsiz teknik pilot', beats=[
        EditBeat(1, 4, 8, '', 'Orta bölüm'),
        EditBeat(2, 0, 4, '', 'Başlangıç'),
        EditBeat(3, 8, 12, '', 'Son bölüm'),
    ])
    renderer = FFmpegVerticalRenderer(width=720, height=1280, fps=30)
    draft = renderer.render(source_video=source, narration_audio=audio,
                            plan=plan, output_path=out / 'vertical-draft.mp4')
    srt = ('1\n00:00:00,000 --> 00:00:04,000\nViralTR • Yalnızca teknik test\n'
           'Özgür, güvenli üretim zinciri hazır mı?\n\n'
           '2\n00:00:04,000 --> 00:00:08,000\nTürkçe altyazı: ç ğ ı İ ö ş ü\n'
           'Üç bölüm, temel kurgu ve dikey kadraj.\n\n'
           '3\n00:00:08,000 --> 00:00:12,000\nKaynak görüntü ve test sesi sentetiktir.\n'
           'Kampanya videosu değildir; yayımlanmaz.\n')
    (out / 'subtitles-tr.srt').write_text(srt, encoding='utf-8')
    final = out / 'pilot-vertical-tr.mp4'
    run('ffmpeg', '-v', 'error', '-y', '-i', draft.name, '-vf',
        "subtitles=subtitles-tr.srt:force_style='FontName=Arial,FontSize=10,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,"
        "Alignment=2,MarginV=35'", '-c:v', 'libx264', '-preset', 'veryfast',
        '-crf', '23', '-c:a', 'copy', '-t', '12',
        '-movflags', '+faststart', final.name, cwd=out)
    probe = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json',
        str(final)], text=True))
    video = next(s for s in probe['streams'] if s['codec_type'] == 'video')
    assert (video['width'], video['height']) == (720, 1280)
    assert video['pix_fmt'] == 'yuv420p' and video['avg_frame_rate'] == '30/1'
    assert abs(float(probe['format']['duration']) - 12) < 0.2
    assert any(s['codec_type'] == 'audio' for s in probe['streams'])
    run('ffmpeg', '-v', 'error', '-i', str(final), '-f', 'null', '-')
    for second in (2, 6, 10):
        run('ffmpeg', '-v', 'error', '-y', '-ss', str(second), '-i', str(final),
            '-frames:v', '1', str(out / f'frame-{second}.png'))
    receipt = dict(status='PASS', media='locally generated synthetic test pattern + tone',
                   permission='No third-party media; user-authorized local technical test',
                   paid_api_calls=0, published=False, subtitles='manually authored Turkish SRT, burned in',
                   limits='No speech synthesis, ASR, campaign permission or platform upload tested',
                   beats=[[4, 8], [0, 4], [8, 12]],
                   elapsed_seconds=round(time.monotonic() - started, 2),
                   width=video['width'], height=video['height'],
                   duration=probe['format']['duration'], codec=video['codec_name'],
                   sha256=hashlib.sha256(final.read_bytes()).hexdigest())
    (out / 'verification.json').write_text(json.dumps(receipt, ensure_ascii=False,
                                                    indent=2), encoding='utf-8')
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
