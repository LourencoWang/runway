# Runway v2.1: pre-registration

Written and committed on 6 December 2026, after the v2 results were known and before any v2.1 data was downloaded or any v2.1 model was fitted. Changes after this commit are listed at the end with their reasons.

## Why v2.1 exists, and what has already been seen

v2 (see `PREREGISTRATION.md`) tested a UK-trained model on 584 companies with balance sheets from 2019 to 2021. It scored AUC 0.681 against 0.648 for the v1 Polish model, a difference that was not significant. The filing signals added +0.114 over ratios alone, which was significant. The training set was very small (178 companies, 39 failed), mainly because the £100,000 asset floor removed two thirds of the downloaded companies, and because the 1 to 4 year horizon left accounts dated 2022 onwards with no survivors and therefore outside every split.

v2.1 is a new study with a new test set. It is not a correction of v2, and v2 stays reported exactly as it was.

Before writing this, the author had seen: the v2 results above; the v2 count of companies at each filter step; and the v2 count of companies and failures by balance-sheet year (for example, 105 companies dated 2023, all failed, which is why survivors cannot be used for those years under the v2 horizon). No model has been fitted or scored on any company whose observation accounts were filed in 2024 or 2025.

## Question

With a one-year horizon, more training data, a lower size floor and more free Companies House warning signs, does a UK-trained model beat the v1 Polish model on companies it has never seen?

## Data

Universe and API as in v2: the same SIC codes, private limited companies incorporated 2008 to 2019, the same Companies House public data API.

**Observation.** Each company is observed at one set of annual accounts (the observation accounts). Only filings dated on or before the filing date of those accounts are used for features. The prediction is made on that filing date, the day the accounts become public.

**Labels (primary horizon: 12 months).**
- **Failed:** an insolvency case of type administration, creditors' voluntary liquidation, compulsory liquidation or receivership that starts within 12 months after the observation accounts were filed.
- **Which accounts:** for any company with a qualifying insolvency case, the observation accounts are the last ones filed before the case started, whatever the gap. If the gap is more than 12 months, the company counts as not failed at this horizon.
- **Not failed:** no qualifying case within 12 months after the filing date, and the filing date is on or before 30 November 2025, so that every company has at least 12 months of follow-up. For a company with no insolvency case, the observation accounts are chosen at random, with a fixed seed, among its accounts filed 1 January 2012 to 30 November 2025.
- **Excluded, as in v2:** struck off or dissolved without an insolvency case, members' voluntary liquidations, and other case types (voluntary arrangements, moratoria).

**Secondary horizon: 24 months,** with the same rules, filing dates on or before 30 November 2024, reported alongside but never used to choose anything.

**Filters,** applied identically to all companies: total assets at least £10,000 (lowered from £100,000 so that small fintechs are included while dormant shells are still removed); at least 12 months old at the balance sheet date; accounts available as iXBRL; at least six of the eight core ratios computable.

**Sampling,** seed 42, extending the v2 draws so v2 downloads are reused: every company currently in liquidation, administration or receivership; the first 60,000 dissolved companies in the seed-42 order (v2 used the first 15,000); the first 15,000 active companies in the seed-42 order (v2 used the first 5,000).

**The original 20** are excluded from training and validation, as before.

## Features

1. **The eight v1 ratios,** unchanged.
2. **The v2 filing signals,** unchanged: days late, SH01, MR01 and TM01 counts in the previous 24 months, cash change, age, accounts type.
3. **New free signals,** each counted from filings dated on or before the observation filing date, over the previous 24 months unless stated:
   - late confirmation statements: number of confirmation statements or annual returns filed more than 14 days after their made-up date
   - auditor changes: filings in the auditors category (resignations and removals)
   - registered office changes: AD01 filings
   - strike-off warnings: first Gazette notices for compulsory strike-off (GAZ1), which Companies House issues when filings are overdue
   - voluntary strike-off applications made and later withdrawn: DS01 followed by DS02
   - lateness of the previous accounts: days late of the accounts filed before the observation accounts, floored at 0

Cleaning as in v1 and v2, with all rules learnt from training data only.

## Splits

By filing date of the observation accounts, so the model never learns from the future:
- **Train:** filed 1 January 2012 to 31 December 2022
- **Validation:** filed 1 January to 31 December 2023
- **Test:** filed 1 January 2024 to 30 November 2025, used once

The v2 test companies (balance sheets 2019 to 2021) mostly fall in the new training period. That is allowed: the new test set has not been used by any model.

## Models

Chosen on validation AUC only:
- **R:** logistic regression on the eight ratios (balanced class weights)
- **RS:** logistic regression on ratios plus all signals (balanced class weights)
- **GB:** monotonic histogram gradient boosting on ratios plus all signals, balanced class weights, monotonic directions as in v2 for the ratios, and riskier-is-higher for every new signal except age; small grid over learning rate 0.05, depth 3 or 5, and 200 or 400 iterations, minimum leaf 20.

The chosen model is refit on train plus validation with the same settings, then scored once on the test set.

## Outcomes

- **Primary:** AUC on the test set at 12 months, with a 95% stratified bootstrap interval (2,000 resamples).
- **Comparisons,** each a paired bootstrap interval for the difference in AUC on the same test companies: chosen v2.1 model vs the v1 Polish model; chosen model vs R (what the signals add); and the new signals' contribution (chosen model vs the same model without the six new signals).
- **Secondary:** the same at 24 months; AUC on the original 20 as a small consistency check (these have been used as a test twice before, so this is descriptive only).
- A difference is called significant only if its 95% interval excludes zero.

## Reported regardless of result

Counts at every filter step, failures per split, validation AUCs for every model and grid setting, and the test results above.

## Changes after this commit

None yet.
