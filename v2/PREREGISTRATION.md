# Runway v2: pre-registration

Written and committed on 5 December 2026, before any v2 data was downloaded. Changes after this commit are listed at the end with their reasons, so readers can see what was fixed in advance and what was not.

## Question

Does a model trained on UK fintech and tech companies, using balance-sheet ratios plus public Companies House filing signals, predict insolvency 1 to 4 years ahead better than the v1 model trained on Polish companies?

## Data

All data comes from the Companies House public data API (free, OGL licence).

**Universe.** Private limited companies registered in England and Wales, Scotland or Northern Ireland, incorporated 1 January 2008 to 31 December 2019, whose SIC codes include at least one of:

| SIC | Activity |
|---|---|
| 64921, 64922, 64929 | Credit granting, mortgage finance, other credit |
| 64999 | Financial intermediation n.e.c. (where most payments and e-money firms sit) |
| 66110, 66120, 66190 | Financial markets, dealing, auxiliary financial services |
| 66220, 66290 | Insurance brokers and auxiliary insurance activities |
| 66300 | Fund management |
| 62012, 63110, 63120 | Software development, data processing and hosting, web portals |

IT consultancy (62020) and other IT services (62090) are excluded because they are dominated by one-person contractor companies.

**Observation.** Each company is observed at one set of annual accounts (the observation accounts). Only information filed on or before the filing date of those accounts is used for features.

**Labels.**
- **Failed:** an insolvency case of type administration, creditors' voluntary liquidation, compulsory liquidation or receivership whose start date is after the observation accounts were filed and between 12 and 48 months after their balance sheet date. For a failed company the observation accounts are the latest ones meeting this rule.
- **Survived:** no insolvency case of any kind, and status still active at least 48 months after the balance sheet date. For a survivor the observation accounts are chosen at random, with a fixed seed, among those whose balance sheet date is at least 48 months before 1 December 2026, so that balance-sheet years roughly match the failed group.
- **Excluded:** struck off or dissolved without an insolvency case, members' voluntary liquidations, and any case that does not fit either definition. These outcomes are ambiguous (many are solvent closures), and the paper reports how many were excluded.

**Size and quality filters,** applied identically to both groups: total assets at least £100,000; company at least 12 months old at the balance sheet date; accounts available as iXBRL (scanned paper accounts cannot be read and are dropped, and the drop rate is reported); the eight core ratios computable for at least six.

**Sampling.** Because the API is limited to 600 requests per 5 minutes, the universe is sampled: every company currently in liquidation, administration or receivership, a random sample of up to 15,000 dissolved companies checked for insolvency history, and a random sample of up to 5,000 active companies. All draws use seed 42.

**Excluded from training and validation:** the 20 companies of the v1 test set, identified by company number.

## Features

1. **The eight v1 ratios,** with the same formulas: X2, X3, X4, X6, X8, X10, X40, X51.
2. **UK filing signals,** each computed only from filings dated on or before the observation filing date:
   - days late: filing date minus the due date (balance sheet date plus 9 months), floored at 0
   - share allotments (SH01 filings) in the previous 24 months, a sign of fundraising
   - charges created (MR01 filings) in the previous 24 months
   - director terminations (TM01 filings) in the previous 24 months
   - cash change: change in cash at bank over the year, divided by total assets
   - age in years at the balance sheet date
   - accounts type: micro-entity, small or abridged, or full

Cleaning follows v1: infinite values from a zero denominator with a positive numerator are set to the training 99th percentile; other missing values take the training median; every feature is winsorised at the training 1st and 99th percentiles.

## Splits

By balance-sheet year, so the model never learns from the future:
- **Train:** balance sheet dates 2012 to 2017
- **Validation:** 2018
- **Test:** 2019 to 2021, used once

The original 20 UK fintechs are a second, separate test set.

## Models

Chosen by validation AUC only:
1. **R:** logistic regression, eight ratios
2. **RS:** logistic regression, ratios plus signals
3. **GB:** gradient boosting, ratios plus signals, with monotonic constraints so that more leverage, less liquidity, more lateness, more charges and more director terminations can never lower the risk score (share allotments and age unconstrained)

Class weights are balanced. Hyperparameters for GB are fixed in advance: 300 iterations, learning rate 0.05, max depth 3, min samples per leaf 20.

## Evaluation

- **Primary:** AUC on the v2 test set, with a 95% stratified bootstrap interval (2,000 resamples).
- **Comparisons,** each a paired bootstrap interval for the difference in AUC: chosen v2 model vs the v1 Polish model on the same test set, and the best ratios-only model vs the best ratios-plus-signals model.
- **Secondary:** AUC on the original 20, reported with its interval and treated as a small consistency check.
- A difference is called significant only if its 95% interval excludes zero.

## Reported regardless of result

Counts at every filter step, the exclusion rate, the iXBRL drop rate per group, validation AUCs for all three models, and test results for the chosen model and the v1 model.

## Changes after this commit

1. **2026-12-05, after the smoke test (100 companies), before any model was fitted on real data.** 10 of the original 20 filed paper accounts, which the iXBRL reader cannot read. For those 10, the balance sheet comes from the figures entered by hand from the same accounts in v1; the filing signals still come from the API. Each record notes its source (`bs_source`). Reason: without this, the secondary test would cover only 10 companies, and the hand-entered figures are the same ones v1 was scored on. This applies to the original 20 only; training, validation and the main test set still use iXBRL accounts only, as registered.
