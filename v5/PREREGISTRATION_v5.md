# Runway v5: pre-registration

Committed on 12 December 2026, before any v5 company was sampled or downloaded. Everything learned before then came only from v4's training (2012-2022) and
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
- **New companies only:** v5 collects only companies no earlier version sampled (`v5/seen_tech.txt` for tech, v4's records
  for the other sectors).
- **Test set (fixed now):** among the new companies, those whose company number's SHA-256, read as an integer, is divisible
  by 5. Collected in the same runs as training, but no model or metric touches them until the final step.
- **Training companies:** the other new companies, plus v4's training and validation companies (one observation each, the phase 1
  inputs added from their cached downloads). v4's 2024-25 test companies are not used at all.
- **Strata and weights, per sector:** up to 4,000 companies drawn at random (seed 5) from each of insolvent status, dissolved
  and active. The share drawn from each stratum is recorded (`v5_sample_<sector>.json`) so results can be reweighted.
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

## Amendments

1. **15 December 2026, during collection, before any v5 model is fitted or any v5 test company is scored.** A hand check of
   145 figures on 22 random companies (`results/figures_check.md`) found two reader errors shared by the model's reader and
   the website's: a loss reserve filed without its minus sign, and a micro-entity accruals line counted inside creditors after
   one year. Both are fixed identically in both readers on branch `reader-fixes-v5` (golden tests 74 of 74). Before training,
   every collected v5 balance sheet is re-read with the fixed reader (`v5/reread.py`, from the download cache) and the counts
   of changed values are reported. The fixed reader goes live on the website only together with v5. Nothing above changes:
   same label, inputs, model, outcomes and bar.
2. **15 December 2026, during collection, before any v5 model is fitted or any v5 test company is scored.** A real filing
   (tagged as current / non-current financial instruments, with no current-assets total) read as blank in both readers. Both
   now read that tagging and add current assets up from their parts when no total is tagged (branch `reader-fixes-v5`,
   `tests/test_reader_fi.*`). The re-read step (`v5/reread.py`) also covers v4's training and validation rows and recomputes the
   phase 1 inputs, which depend on the balance sheet, so every training row is read the same way. The training and export
   scripts (`v5/train.py`, `v5/export_site.py`) were written and run only on made-up companies (`tests/test_v5_dryrun.py`).
   Nothing in the question, sample, label, inputs, model, outcomes or bar changes.
3. **16 December 2026, during collection, before any v5 model is fitted or any v5 test company is scored.** Two analyses
   are added; nothing registered above is removed or changed.
   - **An extra comparison.** The registered v4 baseline keeps Bank Rate. On v4's own test, removing Bank Rate cost 0.046 AUC
     (economy group, `results/RESULTS.md`), while in the 2023 check it made no difference, and filing date alone predicts the
     label (0.60 to 0.63). So the registered comparison may favour v4 for reasons that say nothing about the companies. v4 is
     also refit without Bank Rate (same rows, same settings), and v5 is compared with it (paired difference, same bootstrap).
     This is reported next to the registered comparison and is not part of the shipping rule.
   - **A second version of v5 with Bank Rate.** v5 is also trained with `bank_rate` and `bank_rate_chg` added back (same rows,
     settings, seeds and weights). The shipping rule is applied, unchanged, to each version against the registered v4
     baseline. The version that passes in more sectors ships; if they tie, the version without Bank Rate ships. Only one
     version goes on the site. Because two versions are scored on the test set and the one that passes more is kept, the
     shipped version's test AUC is slightly optimistic; both versions' results are reported in full.
   - **Disclosure.** If the version with Bank Rate ships, the results say: "Bank Rate was included; in testing, part of its
     contribution reflected when companies in the sample filed."

   Code: `v5/train.py`, `v5/export_site.py`, `v5/ship_site.py` on branch `reader-fixes-v5`, run only on made-up companies
   (`tests/test_v5_dryrun.py`, which also forces the Bank Rate version through export and the browser engine).
4. **16 December 2026, during collection, before any v5 model is fitted or any v5 test company is scored.** The v5 tech
   sample has only 28 failures in 11,181 filings (most new-to-Runway tech companies that failed had already been sampled by
   earlier versions), so the tech test set will hold about 5 failures: too few for the bar to be met or failed on evidence.
   Three changes, made before any result is known:
   - **A fresh tech test set.** Tech companies (same SIC codes) incorporated 2020 to 2022, a range no version of Runway
     ever sampled, drawn at random (seed 5): up to 2,000 with insolvent status, 1,000 dissolved and 1,500 active. Same
     observation rule and label as the main sample. Every one is a test company and never trained on. Collected first
     (`v5/collect.py`, `tech_young`); collection then stops until the early tech result exists, then finishes the other sectors.
   - **The tech result comes first, from its own fit.** As soon as the fresh tech set is collected, v5 is fitted once on all
     training rows collected by then (every training company in every sector, re-read as in amendments 1 and 2; the test
     companies, the fresh tech set included, never used), with the registered settings and both versions of amendment 3,
     and scored once on the fresh tech set against the v4 baseline refit on the same rows (`v5/train.py`, `V5_EARLY_TECH`).
     The bar and the version rule are unchanged: AUC low end above 0.60 and AUC not lower than the v4 baseline; if both
     versions pass, the one without Bank Rate. If it passes, that fit is the model used for tech on the site. Also reported:
     the v4 model as on the website, scored on the same companies.
   - **A sector that fails keeps v4.** Any sector that does not pass (tech on the fresh set, the others in the final run)
     keeps its current v4 rating instead of losing it, and the site says which model rates it. The final v5 run, after
     collection finishes, is as registered for the other sectors; the fresh tech set is not scored again.

5. **16 December 2026, 16:45 UK time, before any v5 model is fitted or any fresh tech company is scored.** Re-reading every
   training filing with the fixed reader (amendments 1 and 2) runs at about 30 filings a minute, limited by Companies
   House's request limit, so re-reading every sector before the early tech result would delay it by two to three days.
   One change to amendment 4, made before any result is known:
   - **The early tech result trains on tech rows only.** The fit in amendment 4 uses the tech training rows (v5's tech
     training companies and v4's tech training and validation rows, all re-read with the fixed reader), not every sector.
     The fresh tech test set, the settings, seeds, both versions, the v4 baseline (refit on the same tech rows), the bar
     and the version rule are unchanged. If tech passes, this tech-only fit is the model used for tech on the site.
   - **The final run is unchanged.** It trains on every sector as registered (the code refuses a tech-only setting outside
     the early tech step) and does not score the fresh tech set.

   Code: `V5_SECTORS` and `V4_SECTORS` in `v5/reread.py` and `v5/train.py` on branch `reader-fixes-v5`, run only on made-up
   companies (`tests/test_v5_dryrun.py`).

6. **20 December 2026, after the final run's results were known.** This one is not made in advance, so it is reported as
   such. Amendment 4 took tech out of the final run: tech is decided by its own early fit on the fresh tech set, and the
   final run "is as registered for the other sectors". But `v5/train.py` still counted the final run's tech row when it
   chose between the two versions of amendment 3. On the four other sectors both versions pass in all four, a tie, so by
   amendment 3's tie rule the version without Bank Rate ships. Counting the tech row, the version without Bank Rate missed
   the v4 baseline there by 0.0002 AUC (0.8343 against 0.8345, on 9 failures) and the Bank Rate version would have
   shipped. The code now counts and ships only the four other sectors, records both counts (`amendment_6_version_count`
   in `results_v5.json`), and the final run is repeated unchanged otherwise (same rows, settings and seeds, so the same
   scores). Tech keeps its early fit. Both versions' results stay reported in full.
