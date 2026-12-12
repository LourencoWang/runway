# Runway v5: pre-registration (DRAFT)

Status: draft, 12 December 2026. It becomes binding when committed with the word DRAFT removed, which must happen before
any v5 company is sampled or downloaded. Everything learned before then came only from v4's training (2012-2022) and
validation (2023) companies: `v5/diagnose_v4.py`, `v5/phase1.py`. No 2024-25 test company has been scored since the v4 test.

## Question

Does a model trained on a population-like sample, with every filing per company and the phase 1 inputs, rank UK companies
by their chance of entering insolvency within 12 months better than v4, on companies no version of Runway has seen?

## What changed since v4, and why

| Change | Evidence (2023 validation, v4 companies) |
| --- | --- |
| Bank Rate inputs removed | AUC 0.767 with them, 0.769 without; filing date alone predicts the label (0.60 to 0.63), so time inputs pick up sample make-up |
| Companies that closed without insolvency are sampled and kept as non-failures | v4 dropped them, so "non-failure" meant "still active today" |
| Up to 3 filings per company instead of 1 | v4 saw failures at their last accounts and others at a random one |
| New inputs read from each accounts document | +0.024 AUC (95% range +0.013 to +0.033) |
| Winding-up petitions from The Gazette | Added in phase 1; see `phase1_results.json` |
| Regularised LightGBM settings | Best of 40 settings searched on 2012-2021 against 2022, never on 2023 |

## Sectors

The five v4 sectors (tech, information and communication, wholesale and retail, construction, professional services), with
the same SIC lists and order (`v4/runway_v4.py`, `SECTORS`). Real estate stays out.

## Sample

- **Universe:** v4's universe files: private limited companies incorporated 2008 to 2019 with a sector code, every status.
- **Never-seen companies:** every company in any v1, v2.1, v3 or v4 sample is excluded from the test set.
- **Test set (fixed now):** among never-seen companies, those whose company number's SHA-256, read as an integer, is divisible
  by 5. Collected in the same runs as training, but no model or metric touches them until the final step.
- **Training companies:** all other companies, including those in earlier samples (their downloads are reused).
- **Strata and weights, per sector:** every company in an insolvent status, up to 6,000 dissolved and up to 6,000 active, drawn
  at random (seed 5). The share drawn from each stratum is recorded so results can be reweighted to the universe.
- **Observations:** up to 3 accounts filed between 1 January 2014 and 30 November 2025 per company: for a company that entered
  insolvency, the last accounts filed before it began, plus up to 2 others at random; otherwise up to 3 at random.

## Label

A filing is a failure if a qualifying insolvency case (administration, creditors' voluntary or compulsory liquidation,
receivership) began within 12 months after its filing date; the start date comes from Companies House, checked against The
Gazette. Members' voluntary (solvent) liquidations are not failures. Struck-off companies are non-failures. Filings whose
12 months had not ended by 30 November 2026 are dropped.

## Inputs

v4's inputs without `bank_rate` and `bank_rate_chg`, plus the phase 1 groups as defined in `v5/phase1.py`: trends, staff, tax,
director loans, profit and turnover, going concern, filing behaviour, petitions. Every input uses only information dated on or
before the filing date.

## Model

LightGBM, 15 leaves, 400 trees, learning rate 0.03, minimum child samples 200, column sample 0.5, L2 penalty 20, subsample 0.8,
balanced class weights, the average of seeds 1, 2 and 3. Rows are weighted so each company counts once in total. Fit on
training companies' filings up to 2022, checked on their 2023 filings, then refit on both and scored once on the test set.
The baseline is v4 refit on the same rows (its own inputs and settings).

## Outcomes

- **Primary:** test AUC per sector, with 95% bootstrap intervals that resample companies, and the paired difference against
  the v4 baseline.
- **Secondary:** the same reweighted to the universe; share of failures caught when the riskiest 10% are flagged; calibration
  against real failure rates; results for struck-off companies alone; 24-month AUC.

## What ships

A sector is rated on the site if the low end of its 95% interval is above 0.60 and its AUC is not lower than v4's on the same
test companies. Everything above is reported, whatever the outcome.
