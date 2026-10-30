---
name: verify-market-data
description: Validate a Wattlas electricity-market ingestion run before it is allowed to reach the database or the UI. Use after any ingestion, backfill, revision re-fetch, schema change, or edit to a parser, transformer, or zone configuration.
---

# Verifying a Wattlas market-data run

An ingestion that throws no exception is not a verified ingestion. The failure
mode that matters here is silent: a chart that renders cleanly from data that is
incomplete, misaligned, or in the wrong unit. Never report an ingestion or a
data-layer change as complete on the basis of a clean exit code.

Run `python scripts/verify_market_data.py --run <RUN_ID> --format table` and work
through the checks below. If the script does not yet cover a check, perform it
directly and then extend the script — the check belongs in code, not in this
file's prose.

## 1. Scope the run

Establish before checking anything: which zones, which time range, which
resolution (60-min or 15-min MTU), and whether this is a first load, a backfill,
or a revision re-fetch. State it in one line. A revision re-fetch is held to
check 6; a first load is not.

## 2. Completeness, per zone

For every zone in `<ZONE_CONFIG_PATH>`, compare the observed row count against
the expected count for the period at the declared resolution.

- Report gaps **by zone and by hour**, never as an aggregate percentage. A run
  that is 99.7% complete is not 99.7% good if the missing 0.3% is one zone's
  evening peak.
- Distinguish three cases explicitly: **absent** (no row), **null** (row present,
  value missing), and **zero** (a real measured zero). Collapsing these is the
  most common way a gap becomes invisible downstream.
- A zone the source publishes with a known lag is not a gap. Consult
  `<PUBLICATION_LAG_CONFIG>`; if a zone's lag is undocumented, treat the
  shortfall as a failure and document the lag.

## 3. Time and DST boundaries

Timestamps are stored in UTC and displayed in market-local time. Both ends must
be checked.

- Assert the spring-forward day resolves to 23 hourly intervals and the
  autumn day to 25, with no duplicated or dropped local hour. Test this on the
  most recent transition contained in the run, and always on the last transition
  in the dataset when the change touched time handling.
- Assert no timestamp falls on a non-MTU boundary.
- Assert the run's first and last timestamps match the requested window exactly.
  An off-by-one at the boundary is nearly always a timezone conversion applied
  twice.

## 4. Units, signs, and conventions

Check against the schema contract in `<SCHEMA_CONTRACT_PATH>`:

- **MW vs MWh.** Instantaneous power and metered energy are not interchangeable
  and differ by a factor of the interval length. Assert the stored unit matches
  the field's declared unit.
- **Load vs generation.** Assert the series is attributed to the correct
  category, and that generation-by-type sums to within tolerance of total
  generation where both are available.
- **Cross-border flows.** Assert the import/export sign convention matches the
  declared direction for the zone pair. A flipped sign produces a chart that
  looks entirely reasonable and is exactly backwards.
- **Currency and price units.** EUR/MWh unless the zone config says otherwise.
  Negative prices are valid data, not errors — never filter them.

## 5. Sanity bands

Flag values outside the per-zone, per-hour-of-day p1/p99 band computed over a
three-year trailing window.

- Flagged values are **reported, not dropped, not clipped**. A genuine price
  spike or a negative-price hour is signal.
- A flat band applied across all zones will fire constantly on the smaller
  bidding zones. The band is per zone by construction.
- If more than 2% of a zone's rows fall outside its band, the likely cause is a
  unit or scaling error upstream, not an unusual market — escalate to check 4
  before accepting.

## 6. Revision stability

Electricity market data is revised after publication. For any period older than
the settlement window, re-fetch one settled day and diff it against stored values.

- Report the diff by field with magnitude. Small revisions are expected.
- A diff larger than 5% on a settled day is a parser or mapping problem, not a
  revision. Investigate before accepting.

## 7. Presentation layer

If the change touched charts, aggregations, or the API:

- Start the dev server and open every affected view.
- Confirm the axis unit label matches the stored unit from check 4.
- Confirm gaps render as gaps — a line interpolated across a missing hour is a
  correctness bug in a data-visualisation product, not a cosmetic one.
- Confirm the browser console is free of new errors or warnings.
- Screenshot before and after.

## Verdict

Emit a table with one row per check: check, scope, result, and the failing
detail. Then a single line: `PASS` or `FAIL`.

**On any failure: do not publish, do not merge, do not mark the task complete.**
Fix the cause and rerun from check 1 — partial reruns hide faults that the
earlier checks would have caught.

## After a failure

Fixing the instance is half the work. Ask whether the fault could have been
caught by a check that does not yet exist, and if so add it to
`scripts/verify_market_data.py` and to this file in the same change. A verifier
that does not grow after each escape will keep letting the same class of fault
through.
