# ViralTR Scout

ViralTR Scout discovers openly licensed video opportunities and estimates whether
the topic is still under-served on Turkish YouTube.

## v0.1 scope

The first release deliberately separates three jobs:

- **Licensed Discovery:** PeerTube candidates that may enter the automatic
  CC0/CC BY pipeline.
- **Asset Library:** Internet Archive and Wikimedia Commons items stored as
  reusable-footage/topic candidates rather than compared directly with social
  virality.
- **Trend Intelligence:** planned for China-first sources such as Douyin,
  Kuaishou and Bilibili. Copyrighted viral clips are trend signals unless a
  usable license or permission is obtained.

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

Candidates scoring **72+** can enter the shortlist; Telegram receives only the
daily top 3.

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

`.github/workflows/daily.yml` is configured for **07:17 Europe/Istanbul** and
can also be started manually with `workflow_dispatch`.

The workflow restores the previous SQLite database through GitHub Actions cache,
runs the collectors, performs gates/scoring, checks the top viral candidates
against YouTube TR, and sends the top finalists to Telegram.

## Current collectors

- PeerTube — viral lane
- Internet Archive — asset lane
- Wikimedia Commons — asset lane

See `docs/DECISIONS.md` for the decision rules and `docs/ROADMAP.md` for
Vimeo, Telegram feedback and China trend intelligence.
