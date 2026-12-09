# Runway v4: pre-registration

Written and committed on 8 December 2026, before any v4 data was downloaded, any v4 company was sampled, or any v4 model was fitted. The v3 results were also not yet known when this was written (v3's training step had not run). Changes after this commit are listed at the end with their reasons.

## Question

Can one model, told each company's sector, predict insolvency within 12 months for UK companies in four broad sectors plus tech (five before amendment 5), using only free public data, and does it beat simpler baselines on companies it has never seen?

## Sectors

The sector is taken from the company's SIC codes, matched in this order (first match wins):

| Sector | SIC codes |
|---|---|
| Tech and fintech | The 13 codes used in v2.1 (`v2/PREREGISTRATION_v2.1.md`) |
| Information and communication | Section J (divisions 58 to 63), other than the above |
| Wholesale and retail | Section G (divisions 45 to 47) |
| Construction | Section F (divisions 41 to 43) |
| Professional, scientific and technical | Section M (divisions 69 to 75) |
| ~~Real estate~~ (dropped, amendment 5) | Section L (division 68) |

The exact 5-digit code lists are in `v4/runway_v4.py` (`SECTORS`). Codes that return no companies are skipped.

## Data

- **Universe:** private limited companies incorporated 2008 to 2019 with any of the codes above, from the Companies House advanced search, every status.
- **Sample, per new sector, seed 42:** up to 2,000 companies in an insolvent status (liquidation, administration, receivership, insolvency proceedings), up to 4,000 dissolved, and up to 2,500 active. Tech uses the v2.1 sample unchanged.
- **Labels, observation accounts, filters and splits:** exactly as v2.1. A failure is a qualifying insolvency case (administration, creditors' voluntary or compulsory liquidation, receivership) starting within 12 months of the scored accounts' filing date. Train is filed 2012 to 2022, validation 2023, test January 2024 to November 2025. Total assets must be at least £10,000, age at least 1 year, and 6 of 8 ratios computable. 24 months is secondary.
- **Point in time:** every feature uses only information dated on or before the filing date of the scored accounts.

## Features

1. **v2.1 ratios and filing signals,** with two corrections:
   - *Filing deadlines:* a company's first accounts are due 21 months after incorporation, not 9 months after the balance sheet date. Where a change of accounting date (AA01) was filed between 12 months before and 9 months after the balance sheet date, the deadline is the later of 9 months after the balance sheet date and 3 months after the AA01.
   - *Balance sheet reader:* the improved reader from the v3 change log of 8 December 2026. It uses the filing's own net current assets and "total assets less current liabilities" lines, then known extra liability tags, then puts any remaining gap into provisions and other liabilities, or into fixed assets if assets are missing.
2. **The v3 signals,** as defined in `v3/PREREGISTRATION_v3.md`: funding (`raised_ta`, `months_since_raise`, `never_raised`, `cash_left_m`), backers (`vd_lender`, `investor_director`), directors (`n_directors`, `max_prior_cos`, `prior_failure`), grants (`iuk_grant`, `iuk_total`) and economy (`bank_rate`, `bank_rate_chg`).
3. **Sector:** one indicator per sector, with tech as the reference.

## Models

All are fit on train and scored on 2023 validation. Settings are fixed here and not tuned.

- **LR-base:** logistic regression on the v2.1 ratios and signals plus sector indicators. This is the baseline.
- **LR-all:** logistic regression on all features plus sector indicators.
- **LR-int:** LR-all plus sector × {X2, X3, X10, days_late} interactions.
- **HGB:** scikit-learn HistGradientBoosting on all features plus sector. Depth 3, 300 iterations, learning rate 0.05, minimum leaf 50, balanced class weights.
- **LGBM:** LightGBM on all features plus sector (sector as categorical). 15 leaves, 400 trees, learning rate 0.03, minimum child samples 50, subsample 0.8, column sample 0.8, L2 penalty 1, balanced class weights.
- **XGB:** XGBoost on all features plus sector. Depth 4, 400 trees, learning rate 0.03, minimum child weight 5, subsample 0.8, column sample 0.8, positive weight equal to the training ratio of survivors to failures.

**Choice:** the highest validation AUC (pooled across sectors). If a simpler model (LR before trees) is within 0.005 of the best, the simpler one is chosen. The chosen model is refit on train plus validation and scored once on the test set.

## Outcomes

- **Primary:** test AUC of the chosen model on the **new-sector companies** (all sectors except tech), with a 95% bootstrap interval (2,000 resamples), and its paired difference against LR-base refit the same way. These companies have never been looked at in any Runway analysis.
- **Secondary:**
  - test AUC for each sector separately;
  - for tech, labelled as a reused test set (its fourth look);
  - the v2.1 tech model applied unchanged to the new-sector test companies, to show how far a tech-only model travels;
  - 24-month results;
  - validation AUC for every candidate;
  - each data source's coverage per sector.
- **Exploratory, labelled as such:** the chosen model with each feature group removed, on the test set.
- A difference is called significant only if its 95% interval excludes zero.

## What ships to the website

- The chosen model replaces v2.1 only if its new-sector test AUC is at least that of LR-base.
- **Each sector is offered on the site only if its own test AUC has a 95% interval whose lower end is above 0.60.** Other sectors get a clear "not covered" message instead of a score.
- Percentiles on the site ("riskier than 9 in 10") are computed within the company's own sector, from the training companies.
- Accounts made up more than 21 months before the day of the lookup are not scored by default. The site says they are too old and lets the user enter newer figures.

## Reported regardless of result

All of the above, in `results/RESULTS.md` and on the website's method section, including sectors that fail the shipping rule.

## Changes after this commit

**1 (8 Dec 2026, about 20:40 UK time, before any v4 training or results).** Reader changes from an audit of 3,000 real
filings (v4/audit_reader.py; both readers checked against each filing's own arithmetic). Applied to every v4 row by
re-reading the cached documents at training time, so all rows use the same reader:
- retained earnings tagged as a component of `Equity` (FRS 102 equity-classes dimension) are read as the reserve;
- when no fixed-assets total is tagged, fixed assets = property, plant and equipment + intangibles + fixed-asset investments (+ investment property, heritage assets);
- micro-entity format lines: prepayments outside current assets are added to current assets, share capital called up but unpaid to fixed assets, and accruals outside creditors to provisions;
- provisions tagged negative are taken as positive;
- negative totals filed without a minus sign (net current assets, total assets less current liabilities, equity) are flipped only when the flipped value makes the balance sheet add up and the unflipped one does not.
On the audit's 72 problem filings, 71 balance as read afterwards (36 before); the website's reader (worker/worker.js) uses the same steps without the final plug.
Tests: tests/fixtures/reader_golden.json, tests/test_reader_golden.py and .mjs.

**2 (8 Dec 2026, about 20:50 UK time, before any v4 model was fitted or any v4 result seen).** Directors' appointment
histories are no longer downloaded (from Kaggle run 3 and the Colab tech run onwards), and the three features built from
them (`investor_director`, `max_prior_cos`, `prior_failure`) are removed from every v4 candidate. `n_directors` stays
(it comes from the officers list, which is still downloaded). Reason: in v3 none of these signals was chosen or improved
validation AUC, and the lookups are the largest remaining share of rate-limited downloading (about 5 to 6 hours).
Rows collected earlier with appointment data keep it, but it is not used.


**3 (9 Dec 2026, about 01:50 UK time, before any v4 model was fitted or any v4 result seen).** The filing-deadline
correction in Features 1 was itself wrong. Companies House rules for private companies: first accounts covering more than
12 months are due by the later of 21 months after incorporation and 3 months after the balance sheet date; any other
accounts, including first accounts covering 12 months or less, are due 9 calendar months after the balance sheet date.
The earlier wording (and the code used by the running downloads) took the later of 9 months and 21 months for every first
set of accounts, which was too lenient on late first filings. `due_date` in `v4/runway_v4.py` now follows the rules above,
counts calendar months instead of 274 days, and keeps the AA01 rule (now 3 calendar months after the change). Because
`days_late` and `prev_days_late` were stored by the downloads with the old rule, both will be recomputed for every record
with the corrected function from the cached filing histories before training, and the training log will report how many
values changed. Found by an external review of the website on 9 Dec 2026; the website's explanation text uses the same
rules (its model input stays on v2.1's 274-day rule until a new model ships).

**4 (9 Dec 2026, about 02:00 UK time, before any v4 model was fitted or any v4 result seen).** Further corrections from
the same external review, and from checking the code against it:
- *COVID filing extensions.* The Companies etc. (Filing Requirements) (Temporary Modifications) Regulations 2020 gave 3 more
  months to accounts whose deadline fell between 27 June 2020 and 5 April 2021, 42 days instead of 14 to confirmation
  statements, and 31 days instead of 21 to register a charge. Training (filed 2012 to 2022) spans this window, so without
  it on-time 2020-21 filings would count as up to 3 months late. `due_date`, `conf_grace` and `charge_public` now apply it.
- *First accounts.* Accounts are treated as a company's first only if none earlier are on the register **and** they end no
  more than 18 months after incorporation; older companies whose early accounts are missing are not treated as first-time filers.
- *Point in time for charges.* The venture-debt signal (`vd_lender`) counts a charge only once it would have been public
  (21 days after creation, 31 in the window), not from its creation date.
- *Recompute.* `days_late`, `prev_days_late` and `conf_late_24m` are recomputed for every record before training by
  `refresh_lateness`, from the filing histories (from the cache, downloaded where missing); the counts of changed values are
  written to the results. Tests: tests/test_v4_deadlines.py.
- *Known limitation, not changed:* `n_directors` counts directors by their effective appointment and resignation dates, not
  the dates those changes were filed, so a late-reported resignation is visible slightly early. The pre-registered
  feature-group removal (exploratory) shows how much the directors group matters.
- *Added exploratory analyses (labelled as such, not used for any decision):* the new-sector test restricted to accounts
  filed by 30 September 2025, so every outcome had at least two extra months to reach the register; and, for each sector,
  the share of failures caught when 10% of survivors are flagged, with a 95% bootstrap interval and the failure count.

**5 (9 Dec 2026, about 04:20 UK time, before any real estate company was downloaded and before any v4 model was fitted or
any v4 result seen).** The real estate sector (Section L, division 68) is dropped from v4, which now covers four new sectors
(information and communication, wholesale and retail, construction, professional services) plus tech. Reason, stated
plainly: time. Every request goes through one Companies House key limited to 600 requests per 5 minutes, and real estate was
the last sector in the download order, worth about 7 hours of downloading. It was chosen because it is the sector least like
the startups Runway is built for, not because of anything seen in data. Dropping it changes no other company's sector (it was
last in the assignment order) and no feature, model, split or decision rule. Real estate companies get the site's "not
covered" message. The study question in the summary now reads "four broad sectors plus tech".

*Note on amendment 5 (9 Dec 2026, about 14:15 UK time).* The Kaggle run already in progress when amendment 5 was made
used the earlier code, which still listed real estate, so after finishing the four kept sectors it began downloading real
estate companies (about 400 by 14:10). Those records are excluded by `SECTOR_ORDER`, are not used in training or testing,
and will not be looked at; the run is left to pause on its own so the other sectors' output is saved intact.
