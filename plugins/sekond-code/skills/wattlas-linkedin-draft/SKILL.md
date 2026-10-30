---
name: wattlas-linkedin-draft
description: >-
  Produce the next scheduled Wattlas LinkedIn post, in advance, as a
  copy-paste-ready block. Runs the fixed three-pass pipeline: marketing-skills:social
  to draft, humanizer to strip AI tells, fact-check to verify every number against
  the current site data on an independent path, then attaches the Wattlas section
  links that carry the message. Reads slot, topic and seed facts from the campaign
  plan; never invents a number; hard-blocks delivery on an unverified claim. Use
  when asked to draft the next Wattlas post, prepare the Sunday or Thursday post,
  or produce the next LinkedIn draft.
user-invocable: true
argument-hint: "[optional: a slot date, or 'sunday' / 'thursday'; default is the next due slot]"
---

# Wattlas LinkedIn draft (router)

The canonical skill lives in the G-Brain workspace. This user-level router exists
so the pipeline is reachable from the Wattlas repo and from any other project on
this machine, not only from a session opened inside G-Brain.

**Do this now, before anything else:**

1. Read the canonical skill in full:
   `C:\Users\Sebastian\Documents\G-Brain\skills\wattlas-linkedin-draft\SKILL.md`
2. Follow it exactly. It is the authority; nothing in this file overrides it.
3. It depends on three other skills, invoked in its Phases 1-3:
   `marketing-skills:social`, `humanizer:humanizer`, and `fact-check`
   (whose own canonical file is `C:\Users\Sebastian\Documents\G-Brain\skills\fact-check\SKILL.md`).
4. The campaign plan it reads is
   `C:\Users\Sebastian\Documents\G-Brain\memory\reference\wattlas-linkedin-campaign.md`.

Do not summarise or reconstruct the procedure from this description. It carries
the frontmatter and the pointers, nothing else.

## If the canonical file is missing

Say so and stop. Do not improvise a drafting pipeline — a post that ships with an
unverified number costs more than a missed slot.

## Keeping this honest

The description above is duplicated from the canonical file so routing works. If
you edit the canonical skill's `description` or `triggers`, update this file too,
or Claude Code routes on a stale description.
