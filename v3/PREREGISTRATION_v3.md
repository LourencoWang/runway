# Runway v3: pre-registration

Written and committed on 7 December 2026, before any v3 data was downloaded or any v3 feature was computed or fitted. Changes after this commit are listed at the end with their reasons.

## Why v3 exists, and what has already been seen

v2.1 (see `v2/PREREGISTRATION_v2.1.md`) scored AUC 0.73 (95% CI 0.70 to 0.76) on 2,021 test companies whose accounts were filed January 2024 to November 2025. Its known blind spot is funding: startups usually fail when the money runs out, and annual accounts that are months old say little about the next raise.

The v2.2 trial (7 December 2026, `v2/v22_trial.py`) added year-on-year changes in working capital and equity. It did not beat v2.1 on validation (0.777 against 0.783), and on the test set it added +0.004.

**The test set has now been looked at twice** (v2.1 once, v2.2 once). No fresh test set with a full year of follow-up exists: every company in a qualifying insolvency status was already sampled, and accounts filed after November 2025 do not yet have 12 months of follow-up. v3 therefore uses the same test set for a third look, and **every v3 test result is reported as provisional**. Model choice uses the 2023 validation set only, as before.

Before writing this, the author had seen the v2.1 and v2.2 results above, the v2.1 ablation of the filing signals, and nothing else about funding, backers, directors or grants in this data.

## Question

Do free public signals about funding, backers, directors and grants improve on v2.1 for UK tech companies?

## Data

Same companies, same observation accounts, same labels, same filters and same splits as v2.1 (train filed 2012 to 2022, validation 2023, test January 2024 to November 2025). Primary horizon 12 months; 24 months secondary. The original 20 v1 companies stay excluded.

**Point in time.** Every new feature uses only information dated on or before the filing date of the observation accounts. Where a source only gives today's state (for example a company's current status), it is used only together with a dated event on or before the filing date, as set out below.

New downloads from the Companies House public data API: each company's charges, each company's officers, and each serving director's list of appointments. Insolvency case dates for other companies are fetched only where needed for the founder track record. Grants come from the two UKRI "Innovate UK funded projects since 2004" spreadsheets.

## New features

**Funding (F)**
- `raised_ta`: new equity in the year to the balance sheet date, divided by total assets. Measured as the rise in called-up share capital plus share premium between the prior and current year-end figures printed in the same filed accounts. Where those lines are not tagged, it is the change in total equity minus the change in the profit and loss reserve. Missing when there are no prior-year figures, and negative values are kept (share buybacks, capital reductions).
- `months_since_raise`: months from the latest share allotment (SH01) filed on or before the filing date to the filing date. Where there is none, months since incorporation, with `never_raised` = 1.
- `cash_left_m`: estimated months of cash left on the filing date: cash divided by monthly burn, where monthly burn is (prior cash minus cash) divided by 12, minus the months between the balance sheet date and the filing date. Where cash did not fall, it is set to the cap. Clipped to the range -24 to 60.

**Backers (B)**
- `vd_lender`: 1 if any charge created on or before the filing date names, among the persons entitled, a lender on the fixed venture debt list below.
- `investor_director`: 1 if any director serving on the filing date held 5 or more other directorships that were all active on that date.

Venture debt list, fixed here, matched case-insensitively on the name containing any of: Silicon Valley Bank, SVB, HSBC Innovation, Kreos, Columbia Lake, Harbert, Hercules Capital, Claret Capital, Atempo, Bootstrap Europe, Triple Point, Espresso Capital, Viola Credit, Pemberton, BlackRock Venture, Trinity Capital, Runa Capital Credit, Fasanara, Boost&Co, Boost Capital, Calm Waters, Arrow Global Venture, Beechbrook, Shard Credit.

**Directors and founders (P)**
- `n_directors`: directors serving on the filing date.
- `max_prior_cos`: the largest number, across serving directors, of other companies they had been appointed to before the filing date.
- `prior_failure`: 1 if any serving director had been a director of another company, appointed before the filing date, that is now in liquidation, administration, receivership or insolvency proceedings and whose insolvency case started before the filing date. Companies that went through liquidation and were later dissolved are missed, because finding them would need a call per dissolved company. This undercounts past failures; the limitation is reported.
- Officer lists are capped at 50 appointments per director, the first page Companies House returns.

**Grants (G)**
- `iuk_grant`: 1 if the company appears as a participant in an Innovate UK funded project whose project start date is on or before the filing date. Matched on company registration number where the spreadsheet has it, otherwise on the exact name after lower-casing and removing "limited", "ltd" and punctuation.
- `iuk_total`: log(1 + total grant offered to the company in those projects, £).

All cleaning as in v2.1: medians and 1st to 99th percentile clipping learnt from training data only.

## Models

Fit on train, chosen on 2023 validation AUC only:
- **RS:** v2.1 as is (logistic regression, ratios and filing signals)
- **RS+F:** RS plus funding
- **RS+FBP:** RS plus funding, backers and directors
- **RS+ALL:** RS plus funding, backers, directors and grants
- **GB-ALL:** monotonic gradient boosting on the RS+ALL inputs, depth 3, 200 iterations, learning rate 0.05, minimum leaf 20, balanced class weights, v2.1 monotonic directions for existing inputs and no constraint on the new ones.

The chosen model is refit on train plus validation and scored once on the test set.

## Outcomes

- **Primary:** test AUC of the chosen model, and the paired difference against RS refit on the same data and scored on the same test companies, with 95% bootstrap intervals (2,000 resamples, as before).
- **Secondary:** the same at 24 months; coverage of each new source (share of companies with officer data, charges, prior-year figures and grant matches) in each split; validation AUC for every candidate.
- **Exploratory, labelled as such:** on the test set, the chosen model with each new group removed in turn.
- A difference is called significant only if its 95% interval excludes zero.

## What ships to the website

- v3 replaces v2.1 on the site only if the chosen model is not RS **and** its test AUC difference against RS is above zero.
- The site describes v3 as an improvement only if that difference's 95% interval excludes zero. Otherwise it is described as "similar to v2.1, provisional".
- The live site can only use features it can compute for a new lookup. If the chosen model needs grants and the grant data cannot be served to the lookup service, the best candidate without grants on validation ships instead. That candidate is decided by the validation table above, not by the test set.

## Reported regardless of result

The validation table, test results, coverage of each source, and the exploratory ablation, in `results/RESULTS.md` and on the website's method section.

## Changes after this commit

None yet.
