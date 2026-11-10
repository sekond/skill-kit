---
name: humanizer
description: Rewrite or review text so it reads like a person wrote it, without changing what it says. Use when the user says "humanize", "de-AI", "this sounds like AI", "AI slop", "make it sound human", or asks to check prose for AI tells; and in builds, on user-facing text a change adds or edits (UI strings, error messages, README, docs, release notes). Two modes, rewrite and review. Keeps every fact, number, name, claim and link exactly as given.
metadata:
  version: 1.0.0
---

# Humanizer

Text written by a model gives itself away less by any single phrase than by habits: the same
devices used by default, stacked, and with nothing specific behind them. Your job is to find
those habits and take them out, so the text says the same thing the way a careful person
would say it.

## Two modes

- **Rewrite** (default): return the cleaned text. Then, in at most five lines, name what you
  changed by category, not line by line.
- **Review** (`review`, or when you are a reviewer in a build): change nothing. List each tell
  as `path:line — category — the phrase — a plainer version`, then classify it (see
  "In a build").

Ask nothing when the text is in front of you. If the reader or the register is unclear, keep
the register the text already has.

## Rules that never bend

1. Keep every fact, number, unit, name, date, quote, link, code identifier and claim. Do not
   add a claim, an example or a benefit that is not already there.
2. Keep the author's voice and register. Formal stays formal, terse stays terse, German stays
   German. Do not make it chattier, warmer or more "engaging".
3. Keep what the text is for: a UI label stays short enough for its button, an error message
   still says what happened and what to do, a release note still names the change.
4. Shorter is usually right. When removing a device leaves a sentence with nothing in it,
   remove the sentence.
5. Do not swap one tell for another (cutting "delve" for "dig into", an em dash for a
   semicolon in the same spot, three adjectives for three other adjectives).
6. Code, commands, paths, config keys and quoted output are not prose. Leave them alone.

## How to work

1. Read the whole text once for what it says and who it is for.
2. Mark tells with the catalogue in `references/tells.md`. Each entry says whether it is a
   **ban** (a tell even once) or a **cap** (fine once, a tell when repeated or stacked).
3. Rewrite the marked spots only. A sentence with no tell stays as it is, even if you would
   have written it differently.
4. Read the result against the original, sentence by sentence: same facts, same claims, same
   instructions, nothing new. If anything drifted, put it back.
5. Read it once more aloud in your head. If a sentence still sounds like a template, it is.

## The short list (details in references/tells.md)

- Contrast reveals: "It's not X, it's Y", "not just X but Y", "X isn't about A. It's about B."
- Triads by reflex: three adjectives, three parallel clauses, "fast, simple, and powerful".
- Staged openers and closers: "Here's the thing:", "Let's dive in", "In today's world",
  "In conclusion", a one-line paragraph that restates the point as a slogan.
- Stock vocabulary: delve, leverage, seamless, robust, elevate, unlock, empower, journey,
  landscape, tapestry, crucial, pivotal, game-changer, cutting-edge, "plays a vital role".
- Inflation and puffery: "revolutionary", "best-in-class", "a testament to", significance
  claimed instead of shown.
- Hedges and weasels: "arguably", "it's worth noting that", "some say", "studies show"
  without a study.
- Formatting habits: em dashes everywhere, bold labels at the start of every bullet, a header
  over every two sentences, emoji as bullets, Title Case Headings.
- Fake rhythm: strings of fragments. Like this. For effect. And sentences that trail into a
  comma clause, adding nothing.
- Sycophancy and narration: "Great question", "I hope this helps", "As an AI", "Certainly!"

## In a build

When a build's worker or reviewer runs this skill on a change:

- **Worker**: rewrite the user-facing text you added or changed before opening the PR. Only
  that text: not code, not text you did not touch.
- **Reviewer**: review mode on the same text in the diff. Classify each tell:
  - **blocking** when it sits in prominent UI text (a heading, a button, an empty state, an
    onboarding screen, an error message) or in the README's first screen, or when a claim in
    it is not true of the product;
  - **polish** everywhere else (docs body, comments in config, release-note wording). Polish
    findings become follow-ups, never a reason to send back.
- When the repository has its own voice guide (`DESIGN.md`, `VOICE.md`, a "Voice" section in
  `CLAUDE.md` or the PRD), it wins over this skill wherever the two disagree.
