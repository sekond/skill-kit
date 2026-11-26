---
name: "research-led-design"
description: "Use when asked to design a landing page, website, or app screens from requirements: researches best-in-class existing designs first, then builds an original design adapted to the brief."
---

# Research-led design

Turn the user's requirements into a polished commercial design that draws on what is working today in the category and still looks original. Run the phases in order. Research comes before design, and an approved direction comes before the build.

## Phase 1: Brief

Get these points from the request, the conversation, memory, or files the user attached:

- **Product / offer**: what is being sold, and its price level
- **Audience**: who buys, and how sophisticated they are (B2B decision-maker, consumer, developer, ...)
- **Primary goal**: the single conversion (book a call, sign up, buy, download)
- **Brand**: existing logo, colors, fonts, or a Design System artifact
- **Tone**: e.g. premium/quiet, bold/technical, warm/friendly
- **Must-have sections and content**: pricing, case studies, logos, team, FAQ, ...
- **References**: sites the user likes or dislikes, plus known competitors
- **Constraints**: language(s), page count, deadline, tech target (Design canvas or code)

If something essential is missing, ask once, with at most four questions in one AskUserQuestion call. Fill everything else with sensible defaults and state them. If the user is not present, proceed on stated assumptions.

Check for an existing design system: call list_artifacts with type "Design System". If one is marked default or the user names one, it overrides any palette or type choices made later.

## Phase 2: Research existing designs

Goal: 8–12 strong references, analysed rather than just collected.

1. **Competitors**: search for 3–5 direct competitors or category leaders ("<category> software", "<service> <region>").
2. **Best-in-class in the category**: search curated galleries for the category and page type, for example Awwwards, Godly, Land-book, Lapa Ninja, SaaS Landing Page, One Page Love, Mobbin (apps), Dribbble (only for visual direction, never as proof a layout works).
3. **Adjacent premium**: add 2–3 references from a different industry that has the tone the user wants (e.g. a premium fintech for a B2B consultancy). This is where differentiation comes from.

For each reference, use WebFetch for structure and copy, and the browser (preferred browser per system settings) when visual judgment needs a screenshot. Record:

- URL, and why it was picked
- Layout pattern: hero type, section order, density, grid
- Typography: classification and pairing, scale contrast
- Color: base, accent, how much accent is used
- Proof and trust devices: logos, numbers, testimonials, case studies
- CTA strategy: wording, placement, repetition
- One thing it does exceptionally well and one weakness

Send independent searches in one turn. Stop when patterns repeat; do not exceed roughly 20 fetches.

## Phase 3: Synthesis

Condense the research into a short reference board, not a dump:

- **Category conventions**: what nearly everyone does, because buyers expect it. Keep these.
- **Clichés to avoid**: overused patterns that make a page look templated (generic gradient blobs, stock handshake photos, "Revolutionize your workflow" headlines, three identical icon cards).
- **Winning patterns**: the 4–6 specific techniques worth adopting, each tied to a reference.
- **Gap / differentiation angle**: one sentence on how this design will stand apart.

## Phase 4: Direction (checkpoint)

Propose **one** recommended direction (add a single alternative only if the brief is truly split):

- Concept in one line
- Section architecture: ordered list of sections with each one's job
- Tokens: palette (hex, with contrast-checked text pairs), type pairing (licensed or free fonts, e.g. Google Fonts), type scale, spacing rhythm, radius, imagery style, motion level
- Headline and CTA copy drafts in the brand's language
- What was taken from which reference, and what was changed

Show the brief, the reference board and the direction to the user, and wait for a go before building (plan before build). If the user is away, state the reading taken and continue.

## Phase 5: Build

- **Default target: the Design artifact type.** Call list_types; if Design is listed, create from it and follow the instructions it returns. Build desktop and mobile artboards of the page.
- If the user asked for code (HTML/React) instead, load the frontend-design skill first and build one self-contained page.
- Use real, specific copy written for the brief. Never use lorem ipsum. Run the humanizer skill over the copy if it is available.
- Use only the user's own assets, licensed or free fonts, and original or neutral imagery (CSS/SVG shapes, abstract illustration, product UI). Never take images, logos, illustrations or copy from the reference sites.

## Phase 6: Review

Before delivering:

1. Look at the rendered result (screenshot or Design preview) on desktop and mobile widths.
2. Run the web-design-guidelines skill against it, or check its points manually: contrast, hierarchy, tap targets, focus states, alt text.
3. Check against the brief: is the single conversion obvious within the first screen? Is every must-have section present?
4. Fix the issues before delivery, not after.

## Phase 7: Deliver

Reply briefly:

- The design (artifact card)
- 3–5 bullets: the direction and the main decisions
- The reference list with links, labelled with what each contributed
- One natural next step (e.g. a design system from these tokens, or more pages)

## Guardrails

- Adapt, never clone. Each design must be clearly distinguishable from every individual reference; combine patterns, do not trace a single site.
- Never imitate a real company's branding, name, logo or distinctive trade dress, and never build a page that could pass as another organization's.
- Do not reproduce copyrighted copy, illustrations or photography from references.
- Testimonials, client logos and figures come only from the user. Use clearly marked placeholders ("[Client quote]") when they are missing, never invented ones.