# Runway v5.1: pre-registration

Committed on 20 December 2026, approved by Lourenço the same day, before any v5.1 company is sampled or downloaded and
before any v5.1 model is fitted. Only counts of companies by status were looked at to write it (the `shares` in v5's
`v5_sample_<sector>.json`); no outcome of any new company and no new score.

## Why

Two problems in how version 5 learned, both found after its plan was locked:

1. **Missing details read as a warning sign.** v5 learned only from accounts Companies House holds in electronic form, so
   its new inputs (going-concern wording, filing delay, past accounts and the rest of `P1_COLS` in `v5/train.py`) were
   almost never blank in training. When they are blank, the score rises (on 120 test companies, by 0.12 on average, with 5
   pushed into High; `v6/IDEAS.md`). The site works around this by using v5 only when the accounts were read electronically,
   and otherwise falling back to version 4 (or no rating, for wholesale and retail).
2. **A change of accounting date (AA01) counted as accounts.** `accounts_list()` in `v4/runway_v4.py` accepts any filing in
   the "accounts" category with a made-up date, and AA01 forms have one. When one was picked as a company's accounts, the
   document had no figures and the observation was dropped, most often a failing company's last filing. Found by the
   independent audit of 20 December 2026; the website was fixed that day, the training data was not.

## Question

Does v5.1, trained (a) with v5's new inputs blanked together for a random 1 in 5 of its training rows and (b) on companies
read with real accounts only, rank failures at least as well as v5, on companies no version of Runway has seen, while
giving close to the same score when those details are missing?

## What changes (and nothing else)

- **AA01 fix.** When choosing a company's accounts, filings of type AA01 are skipped. AA01 dates still count for filing
  deadlines and the input `aa01_24m`, as now. Applied to every company v5 collected (training companies whose filing history
  holds an AA01 in the accounts category are processed again, from the download cache where possible) and to the new test
  companies. Version 4's rows are reused as they were (re-collecting them is out of scope); this is a known limit.
- **Blanking.** In training only, every one of v5's new inputs (`P1_COLS`) is set to blank together for a random 1 in 5 of
  the training rows (`numpy` generator, seed 51). Test rows are never blanked except in the secondary check below.
- **Everything else as in v5's final run:** training rows (v5's training companies and v4's training and validation
  companies, filed up to 2023), label, observation rule, inputs without Bank Rate (the version that shipped), LightGBM
  settings, seeds 1 to 3, company weights, and the cut-off rule (each sector's 70th and 90th percentiles of the training
  rows' scores). v5's own test companies are not used at all: they stay out of training and out of the test.

## Test set (fresh, never used by any version)

- **Sectors:** information and communication, wholesale and retail, construction, professional services.
- **Tech is not tested.** No fresh tech failures exist in Runway's universe: v5 drew every remaining insolvent tech company
  incorporated 2008 to 2019 (9) and 2020 to 2022 (355). Tech keeps its v5 model and its current fallback.
- **Pool:** v4's universe files (private limited companies incorporated 2008 to 2019 with the sector's codes, every status),
  minus every company number any earlier version sampled (v1 to v4's records, `v5/seen_tech.txt`, and every company in v5's
  `v5_sample_<sector>.json`, test and training alike).
- **Draw, per sector:** at random (seed 51) up to 600 companies with insolvent status, 400 dissolved and 500 active; all of a
  stratum if it holds fewer. The share drawn from each stratum is recorded for reweighting.
- **Observations, label, dates:** as v5 (up to 3 accounts filed 1 January 2014 to 30 November 2025; failure = a qualifying
  insolvency case starting within 12 months of filing; filings whose 12 months hadn't ended by 30 November 2026 dropped).
  Every one of these companies is a test company.

## Outcomes

- **Primary, per sector:** test AUC of v5.1 and of v5 (the final run's model, `model_v5.pkl`, exactly as on the site) on
  the same companies, with 95% intervals resampling companies (2,000 resamples), and the paired difference.
- **Secondary, reported in full:** the average absolute change in v5.1's and v5's scores when the new inputs are blanked on
  the test rows, and the share of rows that change band; how many companies and observations the AA01 fix adds back;
  failures caught in the riskiest 10%; AUC reweighted to the universe; calibration by decile; 24-month AUC.

## What ships

- A sector's test must hold at least 50 failed observations, or the sector isn't decided and keeps v5.
- **v5.1 replaces v5 in a sector** if the low end of its 95% range is above 0.60 and its AUC is at most 0.01 below v5's on
  the same companies (point estimates).
- **Scoring without electronic details** (typed-in figures, unreadable accounts): in a sector where v5.1 ships, it also
  scores these companies, instead of version 4 or no rating, only if the average absolute score change from blanking is under
  0.03 in that sector's test. Otherwise the current fallback stays.
- Everything above is reported, whatever the outcome.

## Code

`v5_1/collect.py` (fresh test set and AA01 re-processing, on Kaggle), `v5_1/train.py` (fit and test, on Kaggle), using
`v4/runway_v4.py` and `v5/collect.py`, `v5/train.py` as at the commit that adds this file.
