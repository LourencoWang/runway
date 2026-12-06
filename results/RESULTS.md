# Runway results

All figures are copied from the notebook outputs. AUC intervals are 95% stratified bootstrap intervals (2,000 resamples, seed 42); differences use a paired bootstrap on the same companies. A difference is called significant only if its interval excludes zero.

## v2.1 (pre-registered in `v2/PREREGISTRATION_v2.1.md`, run 6 December 2026)

### What happened to each sampled company (76,591)

| Outcome | Companies |
|---|---|
| Kept | 11,421 (1,132 failed within 12 months) |
| Closed without an insolvency case (excluded) | 56,729 |
| No iXBRL, paper accounts only | 3,726 |
| Members' voluntary liquidation (excluded) | 2,378 |
| Accounts not readable | 2,155 |
| No eligible accounts | 134 |
| Voluntary arrangement, moratorium or no case type (excluded) | 48 |

### Filters

| Filter | Before | After | Failed after |
|---|---|---|---|
| Total assets at least £10,000 | 11,421 | 8,359 | 989 |
| At least a year old | 8,359 | 8,296 | 985 |
| Six of eight ratios computable | 8,296 | 8,259 | 980 |

The original 20 v1 companies are excluded from training and validation. 24-month dataset: 8,053 companies, 1,318 failed.

**Why the splits hold 909 failures, not 980.** Survivors' accounts are drawn only from those filed January 2012 to November 2025, so all 7,279 survivors fall inside the splits. A failed company's accounts are its last ones before the insolvency case, wherever they fall, so 71 failures have accounts filed before 2012 or after November 2025 and sit outside every split. They are not used.

### Splits (12 months)

| Split | Filed | Companies | Failed |
|---|---|---|---|
| Train | 2012 to 2022 | 5,009 | 494 |
| Validation | 2023 | 1,158 | 140 |
| Test | January 2024 to November 2025 | 2,021 | 275 |

### Validation AUC (2023)

| Model | AUC | 95% CI |
|---|---|---|
| R: logistic regression, ratios only | 0.680 | 0.631 to 0.726 |
| **RS: logistic regression, ratios and signals (chosen)** | **0.783** | 0.743 to 0.820 |
| GB depth 3, 200 iterations | 0.761 | 0.718 to 0.805 |
| GB depth 3, 400 iterations | 0.751 | 0.706 to 0.796 |
| GB depth 5, 200 iterations | 0.754 | 0.710 to 0.800 |
| GB depth 5, 400 iterations | 0.736 | 0.691 to 0.781 |

### Test (run once)

| | AUC or difference | 95% CI | |
|---|---|---|---|
| v2.1 (RS, refit on 2012 to 2023) | 0.731 | 0.700 to 0.762 | |
| v1 Polish model, same companies | 0.655 | 0.618 to 0.692 | |
| v2.1 minus v1 | +0.075 | +0.035 to +0.119 | significant |
| v2.1 minus ratios only (R) | +0.041 | +0.006 to +0.076 | significant |
| New signals (RS with vs without the six v2.1 signals) | -0.002 | -0.012 to +0.008 | not significant |

### How the final model sorted the test set (bands as on the website)

High = top 10% of out-of-fold training scores, Medium = next 20%. From `v2/test_casefiles_v21.py`, run on the already-scored test set.

| Band | Companies | Insolvent within a year | Rate |
|---|---|---|---|
| High | 266 | 91 | 34.2% |
| Medium | 512 | 98 | 19.1% |
| Low | 1,243 | 86 | 6.9% |
| All | 2,021 | 275 | 13.6% |

High holds 33% of the failures (91 of 275) but only 10% of the survivors (175 of 1,746); Low holds 31% of the failures but 66% of the survivors (1,157). These shares don't depend on how many failures are in the sample. The failure rate within each band does: the sample over-represents insolvencies (13.6% of test companies, against about 0.5% of companies on the register each year), so the within-band rates above are far higher than they would be in the population. The website therefore reports the shares, not the within-band rates.

Insolvency dates are the earliest date on each case; for compulsory liquidations that is the petition date.

**Secondary, 24 months** (test filed January to November 2024: 1,030 companies, 164 failed): v2.1 0.780 (0.743 to 0.817); v1 0.710 (0.667 to 0.753).

**Original 20 (descriptive only;** they use the v1 labels and have been used as a test before): 0.590 (0.300 to 0.850). All 20 were readable; 10 balance sheets come from the hand-entered v1 figures because those companies filed paper accounts.

The exported website model (`model/model.json`) is the same refit and scores 0.731 on the test set.

## v2 (pre-registered in `v2/PREREGISTRATION.md`, run 5 to 6 December 2026)

Labels: insolvency 12 to 48 months after the balance sheet date. Filters: total assets at least £100,000.

| | |
|---|---|
| Sampled | 21,591 (kept 4,216; 1,031 failed) |
| After filters | 1,408 companies, 590 failed |
| Train 2012 to 2017 / validation 2018 / test 2019 to 2021 | 178 (39 failed) / 100 (17) / 584 (140) |
| Validation AUC | R 0.569, RS 0.682, GB 0.686 (chosen) |
| Test AUC, v2 (GB) | 0.681 (0.631 to 0.726) |
| Test AUC, v1 Polish model | 0.648 (0.595 to 0.697) |
| v2 minus v1 | +0.034 (-0.033 to +0.103), not significant |
| Signals added (GB minus R) | +0.114 (+0.042 to +0.183), significant |
| Original 20 | 0.740 (0.480 to 0.950) |

546 companies dated 2022 to 2025 (394 failed) fell outside the v2 splits, because the 48-month horizon left no survivors in those years. That, with the £100,000 floor, is why v2.1 was designed.

## v1

See `v1/` and `v1/results/`. Polish-trained logistic regression: 0.70 (0.65 to 0.76) on 2,101 held-out Polish companies; 0.57 (0.30 to 0.81) on 20 UK fintechs.

### Time to act (12-month test set, final model, website bands)

Months between filing the scored accounts and the insolvency date, for companies that entered insolvency within a year (`v2/warning_time_v21.py`):

| Band | Failed | Median | Middle half | Over 3 months | Over 6 months |
|---|---|---|---|---|---|
| High | 91 | 5.7 | 3.2 to 8.1 | 76% | 47% |
| Medium | 98 | 7.5 | 4.2 to 10.0 | 83% | 60% |
| Low | 86 | 7.3 | 4.1 to 9.3 | 85% | 64% |
| All | 275 | 7.0 | 3.9 to 9.4 | 81% | 57% |

High-rated failures come sooner than the others, which fits a model that picks up companies already close to the edge. The gap is capped at 12 months by design, because a failure is defined as insolvency within 12 months of filing, so these figures describe how much time a reader had to act, not how early the model spots trouble. The website calls it "time to act" for that reason.
