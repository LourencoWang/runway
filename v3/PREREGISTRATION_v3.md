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

**7 December 2026, about 16:00, still before any v3 data was downloaded or any v3 feature was computed.** Three more routes were added. Model choice is still on 2023 validation only, and the test set is unchanged.

1. **More training rows, at no extra download cost.** Each set of observation accounts also prints the previous year's balance sheet. For training companies only, that prior-year balance sheet becomes an extra row. It is observed on the filing date of the company's previous accounts (from its filing history), labelled by the same 12-month rule from that date, with filing, director and backer features recomputed as of that date. `cash_change`, `raised_ta` and `cash_left_m` are missing for these rows, because there is no year before. A row is added only if that earlier filing date also falls in the training period.
2. **More failures to learn from, training only.** Companies from five neighbouring tech sectors (SIC 62020 IT consultancy, 62090 other IT services, 63990 other information services, 58290 other software publishing, 72190 other natural sciences and engineering R&D), incorporated 2008 to 2019, processed with the v2.1 rules and the v3 features. Sampling, seed 42: companies in an insolvent status first (up to 4,000), then 3,200 dissolved and 800 active. Only rows whose filing date falls in the training period are used. None of these companies enter validation or test.
3. **The economy (M).** `bank_rate`: the Bank of England Bank Rate on the filing date, and `bank_rate_chg`: its change over the previous 12 months, from a fixed table of Bank Rate decisions in the v3 code.

**Candidates, replacing the list above.** Feature sets RS, RS+F, RS+FBP, RS+ALL and RS+ALL+M (logistic regression), plus GB on RS+ALL+M. Each is fit twice: on the v2.1 training rows only, and on the augmented training rows (routes 1 and 2 together). That makes 12 candidates, all scored on 2023 validation, and the best is chosen. The primary comparison is still the chosen model against RS on v2.1 training rows, on the same test companies.

4. **A second track, labelled exploratory: scoring later, as the live site does.** The prediction date is the filing date plus 6 months. Companies whose qualifying insolvency case starts before that date are left out of this track. The label is a case starting within 12 months after the prediction date. Filing, director and backer features are computed as of the prediction date (balance sheets are unchanged), plus `accounts_overdue`: 1 if, on the prediction date, the next accounts were due (21 months after the balance sheet date) and none had been filed. Splits are by prediction date: train to 2022, validation 2023, test January 2024 to May 2025, so every row has 12 months of follow-up. Candidates: RS and RS+ALL+M (logistic regression, v2.1 training rows), chosen on validation. Reported with the paired difference against RS on this track. Any use on the website would need a separate, later decision.

**8 December 2026, about 03:10, while the v3 data download was running and before any v3 feature was computed or any v3 model was fitted.** An external review found that the balance sheet reader sometimes misses a line (for example accruals and deferred income, pension liabilities or minority interests), so the figures it reads do not always add up. v3 therefore uses an improved reader on every row, in this order, stopping as soon as the balance sheet balances to within 1% of total assets (or £1,000): current liabilities from the filing's own net current assets line; long-term liabilities from its own "total assets less current liabilities" line; known extra liability tags; and finally any remaining gap put into provisions and other liabilities (or, if assets are missing, into fixed assets). Every row keeps its company and observation date, and the filters are not re-applied, so the companies are exactly those of v2.1. **The primary comparison becomes the chosen v3 model against RS rebuilt with the improved reader**, on the same test companies. RS with the original reader is also reported, and the share of balance sheets that balanced before and after the change.
