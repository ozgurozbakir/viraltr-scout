# ViralTR Scout — v0.1 decisions

## Purpose

Find video opportunities before they are crowded in Turkish YouTube while keeping
licensing and YouTube originality risks explicit.

## Three lanes

1. **Licensed Discovery** — viral discovery where only CC0 and CC BY can pass
   automatically.
2. **Asset Library** — Wikimedia Commons and Internet Archive are treated as
   footage/topic banks, not directly comparable viral platforms.
3. **Trend Intelligence** — planned for Douyin, Kuaishou, Bilibili and similar
   sources. Copyrighted trend videos are signals, not footage to copy.

## Hard gates

- CC0: PASS
- CC BY: PASS
- Public Domain: REVIEW
- CC BY-SA / NC / ND and unclear licenses: REJECT from the automatic B lane
- Missing creator attribution or obvious third-party footage signals: REVIEW

A high viral score can never override a failed license gate.

## Scoring

Final score:

- Virality / demand: 30%
- Turkey content gap: 30%
- Transformability: 20%
- Freshness: 10%
- Source confidence: 10%

Queue threshold: 72/100. Telegram receives only the daily top 3.

## YouTube originality rule

Source material is input, not the finished product. The production phase must
create a new Turkish script, narration and edit with meaningful added context.
A translated dub/subtitle-only repost is not the target workflow.

## v0.1 limits

- YouTube Turkish-gap detection is heuristic and does not yet translate arbitrary
  source-language titles semantically.
- Telegram is output-only; APPROVE/REJECT feedback buttons are planned.
- Vimeo and China trend collectors are planned after the core run is stable.
- Rights gates are triage, not legal advice or a legal guarantee.
