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

The Scout uses three opportunity tiers:

- **60+** — ADAY. Enters the candidate/Studio intake pool when license and rights
  gates are PASS.
- **67+** — GÜÇLÜ ADAY. Stronger opportunity.
- **72+** — FINALIST. Higher-priority opportunity.

Lowering the opportunity threshold never weakens the license or rights gates.

## Studio v0.1

Rights-cleared 60+ candidates may be placed in the persistent Studio queue. Studio
is source-language agnostic: English, German, French, Chinese, Japanese, Korean and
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
9. uses Turkish semantic analysis to extract topic, summary, content angles and
   short 8-30 second highlight candidates
10. scores **CHANNEL_FIT_SCORE** against the ViralTR channel DNA
11. only **60+ channel fit** proceeds to edit planning; lower scores are preserved
    as `not_channel_fit` instead of being deleted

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

## Channel DNA v1

The main channel is intentionally broad enough for discovery but narrow enough to
build a recognizable identity:

- surprising technology and engineering
- science and nature
- unusual real-world events
- unusual human skill and true stories

The target reaction is: “I didn’t know this”, “How is this possible?” or “Did this
really happen?”. Routine corporate interviews, generic business advice, ordinary
news, celebrity gossip and context-free comedy are penalized by the semantic
channel-fit stage.

Target production format is an original Turkish **45-90 second** story with a
strong opening, narration, meaningful editing/context and only the source material
that is actually useful and legally reusable.


## Production v0.1

A manifest with `status=ready_for_edit_plan` can now be turned into a first
production draft without copying the source narration.

The production flow:

1. creates an original Turkish 45-90 second script and edit plan from the
   semantic understanding + approved highlight ranges
2. keeps every requested visual beat inside an already approved highlight
3. creates deterministic CC BY attribution from the source manifest
4. synthesizes Turkish narration with OpenAI TTS
5. mutes the original source audio
6. renders a 9:16 vertical draft with FFmpeg
7. writes title, description, thumbnail text and attribution files next to the
   draft
8. stops before publishing so the result can be reviewed by a human

Example:

```bash
viraltr-produce --manifest data/studio/<job>/manifest.json
```

For an older manifest that already has transcript/scenes but predates Channel DNA
scoring, re-run only the semantic stage first:

```bash
viraltr-studio-reanalyze --manifest data/studio/<job>/manifest.json
viraltr-produce --manifest data/studio/<job>/manifest.json
```

The local worker defaults are tuned for the current low-memory Studio PC:
`tiny + cpu + int8`. They remain configurable with
`VIRALTR_WHISPER_MODEL`, `VIRALTR_WHISPER_DEVICE` and
`VIRALTR_WHISPER_COMPUTE_TYPE`.


## Unattended local worker

The local PC can now run the full non-publishing workflow with one command:

```bash
viraltr-auto
```

It:

1. downloads the latest private `studio-queue` artifact from Daily Scout
2. imports new candidates without duplicates
3. keeps one Whisper model loaded while processing up to three queued candidates
4. applies Turkish semantic analysis and the 60-point Channel DNA gate
5. re-analyzes older manifests that have transcripts but no Channel DNA score
6. creates up to three new review drafts
7. skips already-rendered drafts
8. continues local work even if GitHub sync is temporarily unavailable

Safety and cost controls:

- **Run lock** — `data/viraltr-auto.lock` lets only one local worker
  (`viraltr-auto` or `viraltr-studio`) run at a time; a second one exits without
  doing anything. A lock older than 6 hours is treated as left by a killed run.
- **Stuck jobs** — a job left in `processing` for more than 6 hours (killed or
  crashed worker) is requeued once; if it gets stuck again it is marked `failed`.
- **Paid retries** — semantic re-analysis and production each get at most 2
  failed attempts per manifest, recorded in `data/studio/<job>/auto_attempts.json`.
  Delete that file to allow another try after fixing the cause.
- **No double payment** — an existing `production/edit_plan.json` (and its
  `narration.wav`) is reused when production is retried. Delete `edit_plan.json`
  to request a new plan.
- **Transcript cap** — at most 60,000 transcript characters are sent to the
  semantic provider (`VIRALTR_SEMANTIC_MAX_TRANSCRIPT_CHARS`).

For the current Windows Studio PC, `Run-ViralTR-Auto.ps1` performs a fast-forward
Git update and runs the worker while appending logs to
`data/logs/viraltr-auto.log`. Native command warnings on stderr are logged and do
not stop the run; success is decided by exit codes.

`Setup-ViralTR-Daily.ps1` registers a Windows Scheduled Task for **16:30**.
Daily Scout is scheduled for 07:23 Europe/Istanbul, but GitHub delays scheduled
runs (recently finishing between about 12:00 and 15:40), so 16:30 picks up the
same day's artifact. The task uses `StartWhenAvailable`, allowing a missed run to
start after the PC becomes available.

The unattended worker **does not upload or publish to YouTube**. It stops at a
local review draft.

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
