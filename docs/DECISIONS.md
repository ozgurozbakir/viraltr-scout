# ViralTR Scout — v0.2 decisions

## Purpose

Find video opportunities before they are crowded in Turkish YouTube while keeping
licensing, reuse rights, originality and quota risk explicit.

## Three lanes

1. **Licensed Discovery** — only CC0 and CC BY can pass automatically.
2. **Asset Library** — Wikimedia Commons and Internet Archive are treated as
   footage/topic banks, not directly comparable viral platforms.
3. **Trend Intelligence** — Douyin, Kuaishou, Bilibili and similar sources are
   trend signals first. Copyrighted clips are not production assets by default.

## Hard gates

- CC0: PASS
- CC BY: PASS
- Public Domain: REVIEW
- CC BY-SA / NC / ND and unclear licenses: REJECT from automatic B
- Missing creator attribution or obvious third-party footage signals: REVIEW

A high viral score can never override a failed license gate.

## Evidence

Each candidate stores a structured license-evidence snapshot in its persisted
payload: source URL, creator, observed license name/URL, gate decisions and the
capture timestamp. This is evidence for review, not a legal guarantee.

## YouTube competition analysis

v0.2 limits semantic search to at most two search calls per candidate. Known
domain phrases receive Turkish variants; otherwise the query builder extracts
topic keywords and preserves proper nouns. YouTube 429 or explicit quota errors
stop further competition calls for that run instead of repeatedly failing.

## Scoring

Final score:

- Virality / demand: 30%
- Turkey content gap: 30%
- Transformability: 20%
- Freshness: 10%
- Source confidence: 10%

Queue threshold stays 72/100. Telegram may show a separate below-threshold
watchlist for observability; it is not approval.

## Trend routing

Trend signals route to exactly one initial lane:

- **B / licensed**: explicit CC0 or CC BY evidence
- **C / permission**: identifiable creator but no reusable open license
- **Topic-only**: no adequate license/permission basis; recreate the topic with
  original script, narration and lawful assets

## YouTube originality rule

Source material is input, not the finished product. The production phase must
create a new Turkish script, narration and edit with meaningful added context.
A translated dub/subtitle-only repost is not the target workflow.
