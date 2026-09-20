# ViralTR Scout + Studio

ViralTR Scout discovers openly licensed video opportunities and estimates whether
the topic is still under-served on Turkish YouTube.

## v0.3 scope

Three lanes stay separate:

- **Licensed Discovery:** PeerTube candidates may enter the automatic CC0/CC BY
  pipeline.
- **Asset Library:** Internet Archive and Wikimedia Commons provide reusable
  footage/topic candidates.
- **Trend Intelligence:** Bilibili, Douyin and Kuaishou are live trend-signal
  collectors. Their content is not automatically reusable production footage.

## Candidate thresholds

The system uses two thresholds:

- **67+** — Telegram candidate / PILOT. Worth human review and production
  feasibility checking.
- **72+** — FINALIST. Higher-priority candidate.

Lowering the notification threshold does not weaken the license or rights gates.

## Studio v0.1

Rights-cleared 67+ candidates are placed in a persistent Studio queue. Studio is
source-language agnostic: English, German, French, Chinese, Japanese, Korean and
other languages follow the same flow.

Studio v0.1:

1. re-checks the license/rights gate before media intake
2. stores the source URL and captured license evidence in a manifest
3. ingests the source media with yt-dlp
4. extracts 16 kHz mono audio with FFmpeg
5. detects visual scene boundaries with FFmpeg
6. uses faster-whisper with automatic language detection
7. stores the original-language transcript with timecodes
8. creates provisional language-agnostic highlight windows
9. waits for a pluggable Turkish semantic-analysis provider to turn those
   provisional windows into Turkish understanding + final highlight reasons

`topic_only` trend signals never enter reusable-media intake. `permission_c`
signals require explicit permission before that changes.

The worker is deliberately separate from the daily GitHub Actions Scout:

```bash
python -m pip install -e ".[studio]"
# FFmpeg/ffprobe must also be installed and available in PATH.
viraltr-studio --db data/viraltr.sqlite3 --work-dir data/studio
```

### Scout → local Studio bridge

Each successful Daily Scout run publishes a small private GitHub Actions artifact
named `studio-queue`. It contains only rights-cleared Studio candidates and
metadata; source media itself is not uploaded.

On the Studio PC, GitHub CLI authentication is used to fetch the latest successful
Daily Scout artifact and merge new candidates into the local SQLite queue:

```bash
viraltr-studio-sync
viraltr-studio
```

The import is idempotent: downloading the same feed again does not duplicate an
existing Studio job.

If no Turkish semantic provider is configured, completed transcription/scene work
is preserved with status `needs_semantic_analysis`; it is not discarded or
pretended to be semantically understood.

## Trend reuse policy

China trend signals are routed conservatively:

- **licensed_b** — only explicit CC0/CC BY evidence
- **permission_c** — identifiable creator, permission/licensing required
- **topic_only** — use the trend/topic as research input; do not reuse the clip

A Bilibili item marked no-reprint is forced to **topic_only**.

## Safety gates

A viral score never overrides licensing.

Automatic PASS:
- CC0
- CC BY

Manual REVIEW:
- Public Domain
- missing creator/provenance
- obvious third-party-content signals

Automatic REJECT from the B lane:
- CC BY-SA
- CC BY-NC
- CC BY-ND
- unclear/unapproved licenses

The rights gate is triage, not legal advice or a legal guarantee.

## Final score

- Virality / demand: 30%
- Turkish YouTube content gap: 30%
- Transformability: 20%
- Freshness: 10%
- Source confidence: 10%

## YouTube originality rule

The source is input, not the finished product. The production workflow is new
Turkish research/script + narration + meaningful editing/context. A
dub/subtitle-only repost is not the target.

## Setup

Python 3.11+:

```bash
python -m pip install -e ".[dev]"
pytest
viraltr-scout --dry-run --skip-youtube

# Local Studio worker
python -m pip install -e ".[studio]"
viraltr-studio --db data/viraltr.sqlite3 --work-dir data/studio
```

Repository secrets:

- `YOUTUBE_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

No extra China-platform API key is required for the initial public-signal
collectors. Optional tuning is documented in `.env.example`.

## Automation

`.github/workflows/daily.yml` runs every morning in Europe/Istanbul and supports
manual `workflow_dispatch`. A push-based recovery trigger is available for the
watchdog.

## Current collectors

- PeerTube — viral lane
- Internet Archive — asset lane
- Wikimedia Commons — asset lane
- Bilibili — live trend lane
- Douyin — live trend lane
- Kuaishou — live trend lane

Chinese platforms may apply anti-bot/geographic controls. A blocked collector is
reported in Telegram and does not stop the remaining pipeline.
