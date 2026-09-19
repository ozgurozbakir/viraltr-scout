# ViralTR Scout — v0.3 decisions

## Purpose

Find video opportunities before they are crowded in Turkish YouTube while keeping
licensing, reuse rights, originality, quota risk and source-access reliability
explicit.

## Three lanes

1. **Licensed Discovery** — only CC0 and CC BY can pass automatically.
2. **Asset Library** — Wikimedia Commons and Internet Archive are footage/topic
   banks.
3. **Trend Intelligence** — Bilibili, Douyin and Kuaishou are live signals first.
   Copyrighted clips are not production assets by default.

## China collector policy

- Bilibili uses the public popular-video feed.
- Douyin uses the public hot-search feed, which is topic-level rather than a
  reusable-video feed.
- Kuaishou uses public homepage hot-rank state when present.
- Every source is isolated: block/empty/error => mark that source unavailable
  for the run and continue.
- No browser bypass, account takeover, captcha solving or private-cookie
  harvesting is part of the system.

## Trend routing

- **licensed_b**: explicit CC0 or CC BY evidence only
- **permission_c**: identifiable creator with no open reuse license
- **topic_only**: insufficient reuse basis; recreate the topic with original
  script/narration/lawful assets
- Bilibili no-reprint => topic_only

## Persistence

Trend signals are stored independently from reusable candidates so popularity
signals cannot accidentally bypass the rights gate.

## YouTube competition analysis

At most two search calls per candidate. YouTube 429 or explicit quota errors stop
further competition calls for that run.

## Scoring

Final candidate score remains:

- Virality / demand: 30%
- Turkey content gap: 30%
- Transformability: 20%
- Freshness: 10%
- Source confidence: 10%

Finalist threshold remains 72/100.

## Originality

A translated dub/subtitle-only repost is not the target. Source material and
trend signals are inputs to a new Turkish research/script/narration/edit.

## Studio v0.1 decisions

- Source language is not a routing criterion. Speech language is detected
  automatically and the original-language transcript is preserved.
- Turkish is the target understanding/production language, not an assumption
  about the source language.
- Only candidates with both license PASS and rights PASS can enter automatic
  reusable-media intake.
- `licensed_b` trend material may enter reusable-media intake;
  `permission_c` waits for explicit permission; `topic_only` remains research
  input and is not downloaded for reuse.
- Scout and Studio are separate runtimes. GitHub Actions keeps doing lightweight
  discovery; a local/persistent worker performs media-heavy work.
- Every Studio job keeps an auditable JSON manifest: source URL, license evidence,
  detected language, transcript, scenes, highlights, provider names and errors.
- faster-whisper is the first local STT implementation and must use automatic
  language detection rather than a Chinese/English hard-code.
- Turkish semantic understanding is a provider interface. Until a semantic
  provider is configured, Studio preserves all completed work and marks the job
  `needs_semantic_analysis`.
- Provisional structural highlights are not represented as semantically verified.
