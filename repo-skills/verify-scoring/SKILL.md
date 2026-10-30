---
name: verify-scoring
description: Guard the StockScore scoring pipeline against silent numerical drift and coverage loss. Use after any change to the factor engine, factor weights, data-provider adapters, normalisation, or fundamentals refresh.
---

# Verifying a StockScore scoring change

The failure mode this skill exists to catch is not a crash. It is a refactor
that shifts composite scores by a few points, breaks nothing, passes the test
suite, and quietly changes what the product recommends. Never report a scoring
change as complete on green tests alone.

Run `python scripts/verify_scoring.py --format table` and work through the checks
below.

## 1. Golden set

The golden set is `tests/fixtures/golden_set.json`: 30 tickers with committed
expected composite scores and expected sub-factor values. Composition is
deliberate — 5 with known missing data, 5 reporting in a non-EUR currency, 5 on a
non-calendar fiscal year, 15 clean.

Recompute all 30 and diff against the fixture.

- **Composite tolerance: 0.5 points. Sub-factor tolerance: 1.0 point.**
- A delta inside tolerance passes silently. A delta outside tolerance fails
  **unless** the change under review explicitly redefines that factor, in which
  case the fixture must be updated *in the same commit*, with the new expected
  values and a one-line rationale per changed ticker.
- Updating the fixture to make a failure go away, without a stated reason, is the
  single worst outcome this skill can produce. If the reason cannot be written
  in one line, the change is not understood well enough to merge.

## 2. Factor-level attribution

A composite delta is not diagnosable on its own. Before passing, print a table:
ticker × sub-factor × delta, sorted by absolute composite delta.

Every composite move outside tolerance must be attributable to a named
sub-factor. An unattributable move — where the composite shifts but no
sub-factor does, or the sub-factor deltas do not reconcile to the composite
under the declared weights — is a failure regardless of magnitude. It means the
aggregation itself changed.

## 3. Missing-data behaviour

For each ticker in the golden set with a known missing factor:

- Assert the pipeline degrades to the **documented** fallback in
  `<FALLBACK_POLICY_PATH>` — neutral-value imputation, weight redistribution, or
  exclusion, whichever the policy states.
- Assert it never coerces to zero silently. A zero on a 0–100 sub-factor is the
  worst possible score, not the absence of a score, and it drags the composite
  in a direction that looks like a real signal.
- Assert the ticker's coverage flag reflects the gap, so the UI can qualify it.

## 4. Provider contract

Against `<PROVIDER_SCHEMA_PATH>`:

- Field names and types match the adapter's expectations. A silently renamed
  upstream field usually surfaces as a null, which check 3 then masks.
- **Currency:** all monetary inputs normalised to a single reporting currency
  before any cross-ticker comparison. Mixing a USD reporter into a EUR-normalised
  ratio produces a plausible number and a wrong ranking.
- **Fiscal-period alignment:** trailing-twelve-month windows are built from
  comparable periods across tickers, not from whatever the provider labels as
  most recent.
- **Restatements:** if a provider revised a prior period, the affected tickers'
  scores are expected to move. Report these separately from code-induced deltas —
  they are not regressions and must not be silenced by a fixture update.

## 5. Coverage and distribution

- Assert the count of scoreable tickers has not fallen. A refactor that improves
  precision by dropping tickers has made the product worse, not better.
- Compare the score distribution against the previous run: mean, median, IQR, and
  the count in each decile. A distribution shift with no individual ticker
  failing tolerance indicates a normalisation change — investigate before
  accepting.

## 6. Presentation layer

If the change touched the UI:

- Start the dev server, open the affected views, confirm the displayed score
  matches the computed score for three spot-checked tickers.
- Confirm tickers with degraded coverage are visibly qualified.
- Confirm the browser console is free of new errors or warnings.

## Verdict

Emit the factor-level diff table from check 2, then a table with one row per
check, then a single line: `PASS` or `FAIL`.

**On failure: do not merge and do not mark the task complete.** Fix the cause and
rerun from check 1.

## After a failure

If a fault reached this skill and was not caught, the escape is the finding —
not the fault. Add the missing assertion to `scripts/verify_scoring.py`, and add
the ticker that exposed it to the golden set, in the same change.
