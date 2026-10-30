---
name: fact-check
description: >-
  Systematic claim-by-claim verification for any content before it ships.
  Modeled on professional fact-checking desks (The New Yorker, ProPublica, IFCN
  standards): extract every verifiable claim, check each against live citable
  sources (never training data), assign a 6-level confidence status, apply
  corrections, and produce a scored pass/fail report. Includes a
  data-derived-claims gate for outputs produced FROM the brain or a database:
  PRODUCER != VERIFIER (re-derive each claim via a different query path) and
  AFFILIATION != AUTHORSHIP (person-to-thing claims resolve through typed
  edges), with delivery hard-blocked on unsupported claims. Use when asked to
  fact check, verify the facts, check the claims, source check, ask "is this
  accurate", verify an output claim by claim, ask whether an output is
  hallucinating, or re-derive every claim.
user-invocable: true
argument-hint: "[what to verify — a file, a draft, or the last output]"
---

# Fact-check (router)

The canonical skill lives in the G-Brain workspace. This user-level router
exists so it is reachable from EVERY project on this machine, not only from a
session opened inside G-Brain.

**Do this now, before anything else:**

1. Read the canonical skill in full:
   `C:\Users\Sebastian\Documents\G-Brain\skills\fact-check\SKILL.md`
2. Follow it exactly. It is the authority; nothing in this file overrides it.
3. Its three convention references resolve from the canonical file's own
   location, so read them from
   `C:\Users\Sebastian\Documents\G-Brain\skills\conventions\`:
   `brain-first.md`, `quality.md`, `untrusted-content.md`.

Do not summarise or reconstruct the procedure from this router. It carries the
frontmatter and nothing else.

## If the canonical file is missing

Say so and stop. Do not improvise a fact-checking procedure from this
description — an invented process that reports "verified" is worse than no
check at all.

## Keeping this honest

The description above is duplicated from the canonical file so routing works.
If you edit the canonical skill's `description` or `triggers`, update this file
too, or Claude Code routes on a stale description.
