# ViralTR Scout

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
