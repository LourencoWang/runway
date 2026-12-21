# Runway results

All figures are copied from the notebook outputs. AUC intervals are 95% stratified bootstrap intervals (2,000 resamples, seed 42); differences use a paired bootstrap on the same companies. A difference is called significant only if its interval excludes zero.

## v5.1 (pre-registered in `v5_1/PREREGISTRATION_v5_1.md`; collected 20 to 21 December, trained and tested once 21 December 2026)

What changed from v5: the AA01 fix (a change-of-accounting-date form had been read as accounts) applied to v5's training companies
(10,536 training companies' records replaced), and the new inputs blanked together for a random 1 in 5 training rows (11,502 rows, 19.9%).
Training: 57,897 rows, 36,721 companies, 4,245 failed. Test: a fresh sample no version had used, 6,968 rows, 3,069 companies, 509 failed.
Kaggle runs: collection versions 27 and 28, training version 29 (scriptVersionId 385885362), export version 30.

AA01 fix, v5's training companies: failed observations kept before and after the fix: tech 8 to 10, information and communication 67 to 74,
professional services 528 to 568 (construction and wholesale and retail are in the run's log).

### Test (run once): AUC with 95% range (2,000 company resamples), v5.1 against v5 as on the site, same rows

| Sector | Companies | Failed | v5.1 | v5 | Difference | Ships |
|---|---|---|---|---|---|---|
| Construction | 1,041 | 257 | 0.767 (0.739 to 0.793) | 0.767 (0.738 to 0.793) | +0.000 (-0.005 to +0.005) | yes |
| Wholesale and retail | 1,009 | 245 | 0.774 (0.746 to 0.802) | 0.771 (0.741 to 0.799) | +0.004 (-0.001 to +0.009) | yes |
| Information and communication | 524 | 7 | 0.794 (0.593 to 0.929) | 0.801 (0.599 to 0.942) | -0.007 (-0.023 to +0.011) | not decided (under 50 failed) |
| Professional services | 495 | 0 | none | none | none | not decided (no failures) |
| All four | 3,069 | 509 | 0.815 (0.797 to 0.831) | 0.814 (0.797 to 0.831) | +0.001 (-0.003 to +0.004) | |

### Secondary (reported in full, as pre-registered)

| | Construction | Wholesale and retail | Info. and comm. | Professional | All four |
|---|---|---|---|---|---|
| Mean absolute score change, new inputs blanked: v5.1 / v5 | 0.087 / 0.137 | 0.090 / 0.136 | 0.067 / 0.082 | 0.071 / 0.084 | 0.082 / 0.119 |
| Share changing band when blanked: v5.1 / v5 | 20.4% / 30.2% | 22.4% / 30.3% | 12.8% / 17.1% | 13.3% / 15.0% | |
| AUC with new inputs blanked: v5.1 / v5 | 0.752 / 0.727 | 0.743 / 0.721 | 0.791 / 0.799 | none | 0.796 / 0.779 |
| Failures caught in the riskiest 10%: v5.1 / v5 | 31.1% / 31.1% | 28.2% / 28.2% | 28.6% / 57.1% | none | 37.3% / 36.5% |
| AUC reweighted to the universe (v5.1) | 0.631 | 0.527 | 0.858 | none | 0.699 |
| AUC, 24-month outcome (v5.1) | 0.755 | 0.756 | 0.770 | none | 0.802 |

Scoring without electronic details: the bar was a mean absolute change under 0.03 when blanked; 0.087 and 0.090, so not met. Typed-in
figures and unreadable accounts keep the fallback (version 4 in construction, no rating in wholesale and retail).

### On the website (21 December 2026)

v5.1 (`model/site_model_v51.js`) scores construction and wholesale and retail when the accounts' electronic details were read; v5 keeps
information and communication and professional services; tech is unchanged. Cut-offs: each sector's 70th and 90th percentiles of the
training rows' v5.1 scores (construction 0.606 / 0.780, wholesale and retail 0.605 / 0.769). The export reproduced every test score
exactly (max difference 0.0) and the browser engine matches Python on 160 test companies (`model/parity_v51.js`).

## v5, final run (pre-registered in `v5/PREREGISTRATION_v5.md`, amendments 1 to 6; run 20 December 2026)

Fit once on every sector's training rows filed to 2022 (checked on 2023), refit on rows filed to 2023, scored once on the test
companies. Kaggle notebook version 25 (first run) and 26 (the same run repeated with amendment 6, same scores, plus the website
export); code at `2a54dd9`. Amendment 6 was written after the results were known: see the pre-registration.

| | Rows | Companies | Failed within 12 months |
|---|---|---|---|
| Fit (filed to 2022) | 46,024 | 31,956 | 2,777 |
| Check (filed in 2023) | 8,840 | 8,721 | 1,396 |
| Test | 12,935 | 6,063 | 998 |

| Sector | Test companies | Failed rows | v5 AUC (shipped) | 95% range | v5 with Bank Rate | v4 baseline (refit, with Bank Rate) | v4 refit without Bank Rate |
|---|---|---|---|---|---|---|---|
| Construction | 1,513 | 339 | 0.7840 | 0.7600 to 0.8089 | 0.7681 | 0.7504 | 0.7742 |
| Information and communication | 883 | 33 | 0.9093 | 0.8693 to 0.9436 | 0.9132 | 0.8928 | 0.8884 |
| Professional services | 1,510 | 270 | 0.8463 | 0.8249 to 0.8667 | 0.8268 | 0.8103 | 0.8333 |
| Wholesale and retail | 1,472 | 347 | 0.7936 | 0.7708 to 0.8155 | 0.7623 | 0.7294 | 0.7741 |
| Tech (not decided here: amendment 4) | 685 | 9 | 0.8343 | 0.6187 to 0.9839 | 0.8415 | 0.8345 | 0.8411 |
| All five pooled | 6,063 | 998 | 0.8293 | 0.8176 to 0.8407 | 0.8104 | 0.7904 | 0.8173 |

Differences (paired bootstrap): v5 minus v4 baseline; v5 minus v4 refit without Bank Rate.

- Construction: +0.0336 (+0.0177 to +0.0495); +0.0099 (&minus;0.0007 to +0.0196)
- Information and communication: +0.0164 (&minus;0.0080 to +0.0421); +0.0209 (&minus;0.0037 to +0.0532)
- Professional services: +0.0361 (+0.0228 to +0.0493); +0.0130 (+0.0038 to +0.0225)
- Wholesale and retail: +0.0643 (+0.0451 to +0.0840); +0.0196 (+0.0071 to +0.0317)

Share of failures among the 10% of rows each model rates riskiest (v5 / v4 baseline): construction 34.2% / 29.2%, information and communication 60.6% / 66.7%, professional services 41.1% / 34.4%, wholesale and retail 32.0% / 21.9%.
Other secondary outcomes (v5, by sector): AUC reweighted to the register 0.758, 0.898, 0.850, 0.860; 24-month outcome 0.768, 0.849, 0.850, 0.756 (same order). Calibration deciles are in `results/results_v5.json`.

Rule: on the four sectors this run decides (amendment 6), both versions pass in all four (low end above 0.60 and AUC at least the v4
baseline's), a tie, so the version without Bank Rate ships for construction, information and communication, professional services
and wholesale and retail. Counting the tech row as the code first did, the Bank Rate version passed in 5 and the other in 4 (tech
0.8343 against 0.8345 on 9 failed rows), and the Bank Rate version would have shipped. Tech keeps its early fit. Information and
communication's test holds only 33 failed rows, so its range is wide. Cut-offs (70th and 90th percentiles of the training rows'
scores) come from the shipped model. On the site since 20 December 2026; v4 scores a company in these sectors when its filing lacks
the electronic details v5 needs, and wholesale and retail is then not rated.

## v5, early tech result (pre-registered in `v5/PREREGISTRATION_v5.md`, amendments 4 and 5; run 17 December 2026)

Fit once on tech training rows (v5's tech training companies and v4's tech training and validation rows, all re-read with
the fixed reader), then scored once on the fresh tech set: tech companies incorporated 2020 to 2022 that were never sampled
before. Kaggle notebook versions 15 (re-read), 17 (fit and test) and 18 (export, no refit); code on branch
`reader-fixes-v5` at `5ee9211`.

| | Rows | Companies | Failed within 12 months |
|---|---|---|---|
| Training (tech, filed to 2023) | 10,734 | 8,822 | 652 |
| Fresh tech test set | 2,119 | 1,097 | 105 |

| Model, on the fresh tech set | AUC | 95% range (companies resampled) |
|---|---|---|
| **v5 without Bank Rate (shipped)** | **0.8265** | 0.7918 to 0.8588 |
| v5 with Bank Rate | 0.8157 | 0.7801 to 0.8490 |
| v4 refit on the same rows, with Bank Rate (the registered baseline) | 0.8082 | 0.7707 to 0.8428 |
| v4 refit on the same rows, without Bank Rate | 0.8166 | 0.7801 to 0.8497 |
| v4 exactly as on the website before 17 December (`model/model.json`) | 0.7837 | 0.7429 to 0.8231 |

Differences: v5 minus v4 baseline +0.0183 (&minus;0.0131 to +0.0506); v5 with Bank Rate minus v4 baseline +0.0075
(&minus;0.0235 to +0.0392); v5 minus v4 refit without Bank Rate +0.0099 (&minus;0.0201 to +0.0391); v5 minus v4 as on the
website +0.0428 (+0.0100 to +0.0746).

Share of failures among the 10% of rows each model rates riskiest: v5 46.7%, v5 with Bank Rate 43.8%, v4 baseline 36.2%,
v4 as on the website 31.4%.

Rule: both versions passed (low end above 0.60 and AUC at least the v4 baseline's), so the version without Bank Rate
shipped for tech. Other sectors keep v4 until the final run. Tech cut-offs (70th and 90th percentiles of the training
rows' scores) come from the shipped model.

## v4 (pre-registered in `v4/PREREGISTRATION_v4.md` with amendments 1 to 5, trained and tested 9 December 2026)

Five sectors in one model, with sector as an input. Full output: `results/results_v4.json`.

### What each band means (descriptive, added 15 December 2026)

From the v4 test set, which had already been used for the test above, so these are descriptive figures, not a new test (`v4/band_lift.py`, `results/band_lift.json`). The failure rate against a typical company is the band's share of the test failures divided by its share of the test survivors, with a 95% bootstrap interval (2,000 resamples of failures and survivors separately). The band cut-offs are each sector's 70th and 90th percentiles of the training scores, a sample rich in failures, so fewer than 10% of real survivors land in High.

| Sector | Band | Test failures | Test survivors | Survivors in this band | Failure rate against a typical company |
|---|---|---|---|---|---|
| Tech | High | 58 | 120 | 7% | 3.2 (2.4 to 4.3) |
| Tech | Medium | 130 | 358 | 20% | 2.4 (2.0 to 2.8) |
| Tech | Low | 85 | 1330 | 74% | 0.42 (0.35 to 0.50) |
| Information and communication | High | 45 | 24 | 6% | 2.0 (1.3 to 3.5) |
| Information and communication | Medium | 137 | 79 | 18% | 1.9 (1.5 to 2.5) |
| Information and communication | Low | 211 | 324 | 76% | 0.71 (0.64 to 0.79) |
| Professional services | High | 29 | 28 | 6% | 1.6 (0.93 to 2.6) |
| Professional services | Medium | 87 | 70 | 16% | 1.9 (1.4 to 2.5) |
| Professional services | Low | 182 | 350 | 78% | 0.78 (0.70 to 0.86) |
| Construction | High | 41 | 29 | 5% | 2.1 (1.3 to 3.4) |
| Construction | Medium | 112 | 100 | 18% | 1.7 (1.3 to 2.1) |
| Construction | Low | 233 | 443 | 77% | 0.78 (0.71 to 0.85) |

Professional services' High band is not clearly above typical: its interval includes 1. Exploratory: among companies still going 6 months after filing, the score ranked failures in months 6 to 12 with AUC 0.75 (tech), 0.71 (information and communication), 0.70 (professional services) and 0.66 (construction), close to the full-year figures; this is used only for wording on the site.

### Rows

| Split | Companies | Failed |
|---|---|---|
| train | 10,479 | 1,512 |
| validation | 2,712 | 647 |
| test | 5,578 | 1,806 |

Filing lateness recomputed under amendments 3 and 4 before any fitting: days_late 10,472, prev_days_late 9,674, conf_late_24m 2,196, records 24,753, no_history 0.

### Validation AUC (2023, all sectors pooled)

| Model | AUC (95% interval) |
|---|---|
| LR-base | 0.750 (0.729 to 0.771) |
| LR-all | 0.715 (0.694 to 0.738) |
| LR-int | 0.716 (0.695 to 0.738) |
| HGB | 0.758 (0.739 to 0.777) |
| LGBM | 0.767 (0.748 to 0.786) |
| XGB | 0.765 (0.746 to 0.784) |

Chosen: **LGBM** (highest; no simpler model within 0.005).

### Test (run once)

**Primary, new sectors pooled** (3,497 companies, 1,533 failed): AUC 0.665 (0.648 to 0.684). LR-base 0.659 (0.642 to 0.678); paired difference +0.0058 (-0.0111 to +0.0221), not significant. The v2.1 tech model applied unchanged: 0.662 (0.644 to 0.681).

| Sector | Companies | Failed | AUC | LR-base | Ships (lower end above 0.60) |
|---|---|---|---|---|---|
| construction | 958 | 386 | 0.665 (0.631 to 0.698) | 0.663 (0.629 to 0.699) | yes |
| info_comm | 820 | 393 | 0.705 (0.670 to 0.739) | 0.691 (0.656 to 0.727) | yes |
| professional | 746 | 298 | 0.696 (0.658 to 0.732) | 0.678 (0.639 to 0.718) | yes |
| tech (reused test set, fourth look) | 2,081 | 273 | 0.766 (0.737 to 0.792) | 0.738 (0.705 to 0.770) | yes |
| wholesale_retail | 973 | 456 | 0.599 (0.562 to 0.633) | 0.626 (0.590 to 0.659) | no |

Model ships: True (new-sector AUC at least that of LR-base). Sectors on the site: construction, info_comm, professional, tech. Real estate was dropped before any data was collected (amendment 5).

24 months, new sectors: AUC 0.794 (0.774 to 0.815), LR-base 0.730 (0.706 to 0.753).

### Exploratory (labelled in amendment 4)

- Reporting lag: new-sector test limited to accounts filed by 30 Sep 2025 (3,249 companies): AUC 0.668 (0.649 to 0.686).
- Share of failures caught when 10% of survivors are flagged: construction 18% (14% to 26%); info_comm 20% (14% to 25%); professional 20% (14% to 27%); tech 31% (24% to 36%); wholesale_retail 12% (9% to 18%).
- AUC change on the new-sector test when each group is removed and the model refit: funding +0.0037 (+0.0001 to +0.0074); backers +0.0000 (+0.0000 to +0.0000); directors +0.0007 (-0.0024 to +0.0041); grants +0.0015 (-0.0016 to +0.0046); economy -0.0461 (-0.0559 to -0.0357); sector -0.0017 (-0.0068 to +0.0036).

### Checks added after the test (16 December 2026, exploratory, raised by an outside review)

**Do inputs push the score the expected way?** Partial dependence of the shipped v4 model on the 400 test companies in
`model/parity_v4.jsonl` (80 in each of the five v4 sectors): each input is set in turn to its 5th, 25th, 50th, 75th and 95th percentile in
those companies, everything else kept as filed, and the score averaged. The last column is the rank correlation between the
input's value and its own contribution (TreeSHAP) across the companies. Script: `v5/directions.js`.

| Input | Values tried | Average score | Expected | Found | Value vs contribution |
|---|---|---|---|---|---|
| Company age (years) | 4.079, 6.008, 7.399, 11.036, 15.047 | 0.372, 0.412, 0.430, 0.466, 0.494 | down | up | +0.91 |
| Current ratio (current assets / short-term debt) | 0.145, 0.872, 1.333, 2.835, 19.286 | 0.409, 0.426, 0.440, 0.435, 0.455 | down | up | +0.42 |
| Working capital / assets | -1.461, -0.031, 0.216, 0.573, 0.932 | 0.377, 0.440, 0.450, 0.458, 0.424 | down | up | +0.49 |
| Equity / assets | -1.85, 0.001, 0.15, 0.559, 0.958 | 0.495, 0.480, 0.429, 0.403, 0.368 | down | down | -0.97 |
| Liabilities / assets | 0.035, 0.435, 0.849, 0.999, 2.786 | 0.408, 0.394, 0.429, 0.466, 0.473 | up | up | +0.92 |
| Quick ratio | 0, 0.034, 0.263, 0.719, 3.779 | 0.595, 0.573, 0.507, 0.418, 0.406 | down | down | -0.93 |
| Accumulated profit / assets | -6.532, -0.189, 0.055, 0.436, 0.77 | 0.485, 0.430, 0.370, 0.385, 0.352 | down | down | -0.86 |
| Days late filing these accounts | 0, 1, 92 | 0.408, 0.435, 0.544 | up | up | +0.59 |
| Directors leaving in 24 months | 0, 1 | 0.424, 0.523 | up | up | +0.22 |
| Months of cash left | -8.653, -0.774, 60 | 0.448, 0.451, 0.429 | down | down | -0.63 |
| Number of directors | 1, 2, 3 | 0.446, 0.427, 0.407 | no clear expectation | down | -0.61 |
| Never issued new shares (1 = yes) | 0, 1 | 0.466, 0.427 | no clear expectation | down | -0.60 |
| Months since last share issue | 24.197, 69.592, 89.934, 129.066, 173.822 | 0.430, 0.432, 0.437, 0.431, 0.448 | no clear expectation | up | +0.36 |

Three inputs go against intuition. Older companies score as riskier in every rated sector (4 to 15 years old: tech 0.23 to
0.33, information and communication 0.36 to 0.51, professional services 0.42 to 0.54, construction 0.44 to 0.54). A higher
current ratio and more working capital add a little risk between the low and middle values. The likely cause is the sample
design, not the companies: failed companies were seen at their last accounts and survivors at a random year, and insolvencies
rose in the later years, when the same companies were older (the filing date alone predicts the label, 0.60 to 0.63; see the
v5 pre-registration). v5 samples up to 3 filings per company and keeps companies that closed without insolvency, which is
meant to remove this. Four or more share issues in 24 months raise the average score (0.437 at none, 0.483 at four); new
equity as a share of assets lowers it slightly (0.444 at none, 0.420 at equal to assets). The check page's ratio table already
says the model gives a higher current ratio slightly more risk, and its age explanation says older companies failed more often
in the training data.

**Director dates.** Some director appointments and resignations reach Companies House after the date they take effect, so an
input counted on the effective date could see slightly into the future. Removing every director input and refitting changed
the new-sector test AUC by +0.0007 (-0.0024 to +0.0041; the drop-one-group results above), so this cannot be inflating the
reported accuracy by more than about 0.004. Directors leaving (TM01) is counted on the date the form was filed.

**Separate models per sector.** v4 is one model with sector markers; removing the markers changed AUC by -0.0017 (-0.0068 to
+0.0036). Separate models per sector were not compared; that is left for a later version.

### On the website

The refit LightGBM model runs in the browser (`model/engine.js`, trees exported by `v4/export_site.py`). `model/parity.js` checks it against Python on 400 test companies: every input, the score and every per-input contribution (TreeSHAP) match. Bands use each sector's own training percentiles (Medium from the 70th, High from the 90th). Bank Rate changes after the training data (18 Dec 2025, 5 Nov 2026) were added to the rate table for live scoring only.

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

## v3 (pre-registered in `v3/PREREGISTRATION_v3.md`, run 7 to 8 December 2026)

v3 asked whether free signals about funding, backers, directors, Innovate UK grants and the Bank Rate, plus extra
training companies from neighbouring tech sectors, improve on v2.1. The plan was committed at 15:44 UTC on 7 December,
before any v3 data was downloaded (changelog entries at 15:55 UTC on 7 December and 03:01 UTC on 8 December, both before
any v3 model was fitted). The test set is the same as v2.1's, so this is its third use; the result is labelled provisional.

### Validation (accounts filed in 2023), 1,158 companies, 140 failed

| Candidate | AUC | 95% CI |
|---|---|---|
| **RS: ratios and filing signals (v2.1's features)** | **0.783** | 0.743 to 0.820 |
| RS + funding | 0.773 | 0.730 to 0.810 |
| RS + funding, backers, directors | 0.779 | 0.741 to 0.816 |
| RS + all new signals | 0.779 | 0.739 to 0.816 |
| RS + all + Bank Rate | 0.774 | 0.734 to 0.813 |
| Gradient boosting, all signals | 0.762 | 0.721 to 0.803 |
| Each of the above trained with neighbouring sectors added | 0.740 to 0.768 | |

### Test (run once): 2,021 companies, 275 failed

| Model | AUC | 95% CI |
|---|---|---|
| Chosen on validation (RS, improved reader) | 0.728 | 0.696 to 0.760 |
| RS with the old reader | 0.731 | 0.700 to 0.762 |

**v3 does not beat v2.1.** None of the new signals was chosen, and adding neighbouring-sector companies lowered
validation AUC every time. The signals are too rare among these companies: in the test set, money raised could be read
for 49%, a venture lender appeared for 0.5% and an Innovate UK grant for 3.8%. Two-year horizon: 0.780 (0.743 to 0.817).
The site stays on v2.1. Full figures: [`v3/results_v3.json`](../v3/results_v3.json).

The improved balance-sheet reader worked as intended on these companies: balance sheets that add up went from 30,984 to
33,532 of 34,810 (89% to 96%). A later audit took it to 99%: see [`reader_audit.md`](reader_audit.md).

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

## Exploratory analyses (not pre-registered)

Run after the main test with `v2/extra_analyses_v21.py`. Treat as exploratory.

### Which filing signals matter (drop one group, refit)

AUC lost when each group is removed. Primary: fit on train, measured on 2023 validation. Test: refit on train plus validation, measured on the test set after the fact.

| Group removed | Validation loss (95% CI) | Test loss (95% CI) |
|---|---|---|
| Filing late (accounts, previous accounts, confirmation statements) | 0.032 (0.015 to 0.052) | -0.003 (-0.014 to 0.010) |
| Leadership changes (directors leaving, office moves, auditor changes) | 0.014 (-0.004 to 0.035) | 0.020 (0.004 to 0.035) |
| New secured borrowing (charges) | 0.010 (0.001 to 0.020) | 0.004 (-0.003 to 0.012) |
| Strike-off warnings | 0.003 (-0.006 to 0.013) | 0.002 (-0.004 to 0.007) |
| Cash change | 0.002 (-0.006 to 0.011) | -0.003 (-0.007 to 0.001) |
| Share allotments | 0.001 (-0.003 to 0.005) | 0.000 (-0.002 to 0.003) |
| Age and accounts type | 0.016 (-0.004 to 0.037) | 0.013 (-0.003 to 0.030) |
| All 14 filing signals | 0.103 (0.061 to 0.147) | 0.041 (0.006 to 0.076) |

Late filing led on validation but added nothing on the test set once the other signals were in; leadership changes led on the test set. The signals overlap, so no single group is a reliable driver. The validation figures are optimistic, because the model was chosen on the same 2023 companies; the test-set figure of +0.04 for all filing signals is the one to quote.

### Fintech against general tech (test set)

| Segment | Companies | Failed | AUC (95% CI) |
|---|---|---|---|
| Fintech (SIC 64, 66) | 889 | 87 | 0.697 (0.633 to 0.761) |
| General tech only (SIC 62, 63) | 1,132 | 188 | 0.742 (0.706 to 0.776) |

### Against simple rules (test set; model AUC 0.731)

| Rule | AUC (95% CI) | Model ahead by (95% CI) | Share flagged | Share of failures flagged |
|---|---|---|---|---|
| Filed these accounts late | 0.561 (0.532 to 0.591) | +0.170 (+0.133 to +0.206) | 17.5% | 28.0% |
| Negative equity | 0.617 (0.585 to 0.647) | +0.114 (+0.077 to +0.152) | 18.4% | 38.5% |
| Late filing or negative equity | 0.650 (0.618 to 0.680) | +0.081 (+0.046 to +0.116) | 31.6% | 57.5% |
| Any filing red flag | 0.553 (0.522 to 0.584) | +0.178 (+0.140 to +0.215) | 49.4% | 58.5% |
| Balance sheet ratios only (model R) | 0.690 (0.657 to 0.721) | +0.041 (+0.006 to +0.076) | | |

The model's High band flagged 13.2% of test companies and 33.1% of failures.

### Probability shown on the website

Platt scaling on out-of-fold training scores: p_sample = sigmoid(-2.157 + 0.773 x logit(score)), training failure rate 10.28%. The site then shifts the log-odds from 10.28% to the Insolvency Service rate of 52.9 per 10,000 companies a year. Check on the test set (shifted to its 13.6% failure rate, by tenth of predicted risk): predicted 6.1% to 45.5%, observed 3.5% to 38.6%; it overstates risk for the safest tenths. Brier score 0.109.

## v2.2 trial: year-on-year changes (7 Dec 2026, exploratory)

Rules written before running (`v2/v22_trial.py`): add the change in working capital / assets and in equity / assets since the previous year-end, taken from the prior-year comparatives in the same filed accounts, plus a "no prior figures" flag (missing changes left missing, not set to zero). v2.1 already had cash change and the previous accounts' lateness. Candidates fit on train and chosen on 2023 validation; both models scored on exactly the same 2,021 test companies. This was a second look at the 2024-2025 test set, so any test gain is provisional.

| | v2.1 (RS) | With changes (RSD) |
|---|---|---|
| Validation AUC (2023) | **0.783** (0.743 to 0.820) | 0.777 (0.737 to 0.814) |
| Test AUC (second look) | 0.731 (0.700 to 0.762) | 0.735 (0.704 to 0.765) |
| Test difference, RSD minus RS | | +0.004 (+0.002 to +0.007) |
| Failures caught when 10% of survivors are flagged | 33.1% | 33.1% |
| Survivors flagged when 33% of failures are caught | 10.0% | 9.7% |
| Median months to insolvency, High-rated failures | 5.7 | 5.7 |

Prior-year figures were usable for 88% of training, 98% of validation and 98% of test companies, so coverage was not the problem. v2.1 won on validation, so under the rules it stays. The change inputs added at most a few thousandths of AUC and no extra failures caught at the same false-alarm rate. Two-year AUC is unchanged at 0.780 (0.743 to 0.817).

### Checking the displayed percentage

Test companies were reweighted by how they were sampled (every insolvent-status company, 60,000 of the dissolved and 15,000 of the active). The weighted failure rate was 4.4% on test (4.6% on training). Against that, the website's percentage (anchored to 52.9 per 10,000 for all companies) looked far too low: companies shown at about 0.4% failed about 3% of the time in the weighted test set. Refitting the Platt scaling with the same weights on the training companies only gave p = sigmoid(-2.993 + 0.774 x logit(score)); on the weighted test set, companies shown at about 11% failed 9.9% of the time and those shown at about 5% failed 5.4%, but it overstated the top end (shown 41%, observed 23%).

Caveat: the sample takes one set of accounts per company (the last before insolvency for failures, a random year for survivors), so a weighted rate is a per-company rate, not a per-company-year rate. A real one-year probability for a given company is likely somewhere between the two anchors. The percentage was removed from the site on 7 Dec 2026; the band and rank stay.
