# ViralTR Scout

ViralTR Scout discovers openly licensed video opportunities and estimates whether
the topic is still under-served on Turkish YouTube.

## v0.2 scope

The system keeps three lanes separate:

- **Licensed Discovery:** PeerTube viral candidates can enter the automatic
  CC0/CC BY pipeline.
- **Asset Library:** Internet Archive and Wikimedia Commons items are reusable
  footage/topic candidates, not directly comparable viral platforms.
- **Trend Intelligence:** China-first sources such as Douyin, Kuaishou and
  Bilibili are modeled as trend signals. Copyrighted viral clips are not treated
  as reusable footage unless licensing/permission supports that use.

v0.2 adds:

- quota-bounded semantic Turkish YouTube query generation
- automatic stop on YouTube quota/rate exhaustion instead of wasting requests
- cross-source topic deduplication
- persisted source-license evidence snapshots
- Telegram run health + below-threshold watchlist
- Trend Intelligence routing contracts: licensed B / permission C / topic-only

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

The finalist threshold remains **72/100**. The Telegram watchlist may show the
best below-threshold items for visibility, but it does not promote them to
finalists.

## YouTube originality rule

The source is input, not the finished product. The intended production workflow
is new Turkish research/script + narration + meaningful editing/context. A
dub/subtitle-only repost is not the target.

## Setup

Python 3.11+:

```bash
python -m pip install -e ".[dev]"
pytest
viraltr-scout --dry-run --skip-youtube
```

Repository secrets used by the scheduled workflow:

- `YOUTUBE_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Optional environment variables are documented in `.env.example`.

## Automation

`.github/workflows/daily.yml` runs at **07:17 Europe/Istanbul** and can also be
started manually with `workflow_dispatch`.

The workflow restores the previous SQLite database, runs collectors and gates,
checks the highest-priority viral candidates against Turkish YouTube and sends a
health summary plus qualified finalists to Telegram.

## Current collectors

- PeerTube — viral lane
- Internet Archive — asset lane
- Wikimedia Commons — asset lane

See `docs/DECISIONS.md` for decision rules and `docs/ROADMAP.md` for the next
steps: Telegram feedback, Vimeo and live China trend collectors.
