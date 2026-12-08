<p align="center"><img src="assets/runway-wordmark.png" alt="Runway" width="480"></p>

<p align="center"><b>Predicting which UK tech startups enter insolvency within a year, from public Companies House filings.</b><br>
<a href="https://runwaycheck.co.uk/">Try it live</a></p>

---

## Headline

Trained on 6,167 UK tech companies (fintech included) and tested once on 2,021 companies it had never seen (accounts filed January 2024 to November 2025), Runway ranks companies that entered insolvency within a year above those that didn't with **AUC 0.731 (95% CI 0.700 to 0.762)**. A model trained on 8,402 Polish companies scored 0.655 on the same companies. The difference, **+0.075 (95% CI +0.035 to +0.119), is significant.**

Every rule (labels, filters, features, splits, models, the test set) was [committed to GitHub](v2/PREREGISTRATION_v2.1.md) before any v2.1 model was fitted or any 2024 to 2025 company was scored. The pre-registration was pushed to GitHub at 02:07 UTC on 6 December 2026 (server timestamp), before the notebook implementing it and before any results were pushed; download and fit times come from the notebook's logs. See [`v2/TIMESTAMPS.md`](v2/TIMESTAMPS.md).

## Proof

Everything below can be checked in this repository.

- **Reads the accounts correctly.** On 3,000 real filings, 99.1% of balance sheets read by Runway add up exactly (88.6%
  before the latest fixes). 72 real problem filings are kept as tests that both readers must pass.
  [Reader audit](results/reader_audit.md)
- **Tested on companies it never saw.** v2.1 ranks companies that failed within a year above survivors with AUC 0.731
  (95% CI 0.700 to 0.762) on 2,021 companies whose accounts were filed in 2024 and 2025. [Results](results/RESULTS.md)
- **Plans written before results.** Each version's rules were committed to GitHub before its data was downloaded or any
  model was fitted: [v2.1](v2/PREREGISTRATION_v2.1.md) (6 Dec 2026, 02:07 UTC), [v3](v3/PREREGISTRATION_v3.md)
  (7 Dec, 15:44 UTC), [v4](v4/PREREGISTRATION_v4.md) (8 Dec, 15:03 UTC). Commit times are in the GitHub history.
- **Negative results reported.** v3's extra signals (funding, backers, directors, grants) did not improve on v2.1
  (test AUC 0.728 vs 0.731), so the site stays on v2.1. [v3 results](results/RESULTS.md)
- **Checked by outside reviewers.** Their bug reports (stale figures, impossible inputs, a missed reserve figure) were
  reproduced, fixed and turned into tests: `tests/`.

## What it does

Enter a company's balance sheet and a few facts from its Companies House filing history. Runway returns:

1. **A risk band** (Low, Medium or High) for insolvency within 12 months, from a logistic regression on 22 features.
2. **Up to three drivers**: groups of features pushing the score up, named only when the company is in the riskiest quarter of training companies for one of them.
3. **Survival levers** for each driver, from a fixed, reviewable lever table.
4. **Rule warnings** for a short cash runway, a going concern warning and negative equity, kept separate from the model.

Scoring runs in the browser, and nothing a visitor types is sent anywhere. The optional company-number lookup (`worker/`) fills the form from Companies House through a small Cloudflare Worker that holds the API key: the filing record from the filing history, and the balance sheet from tagged accounts, read with the same rules as the training data. The browser engine matches the notebook to within 1e-14 on 40 test companies (`node model/parity.js`).

## Results

AUC is the chance the model ranks a random failed company above a random survivor (0.5 is a coin flip). Intervals are 95% stratified bootstrap intervals (2,000 resamples); differences use a paired bootstrap on the same companies.

**Primary: insolvency within 12 months, test set of 2,021 companies (275 failed)**

| Model | AUC | 95% CI |
|---|---|---|
| **Runway v2.1** (logistic regression, ratios and filing signals) | **0.731** | 0.700 to 0.762 |
| v1 model, trained on Polish companies | 0.655 | 0.618 to 0.692 |

| Comparison | Difference | 95% CI | |
|---|---|---|---|
| v2.1 minus Polish model | +0.075 | +0.035 to +0.119 | significant |
| v2.1 minus the same model on balance-sheet ratios only | +0.041 | +0.006 to +0.076 | significant |
| The six new v2.1 signals (chosen model with vs without them) | -0.002 | -0.012 to +0.008 | not significant |

**Secondary: insolvency within 24 months** (1,030 companies, 164 failed): v2.1 **0.780** (0.743 to 0.817), Polish model 0.710 (0.667 to 0.753).

**Model choice, on accounts filed in 2023 (1,158 companies, 140 failed):** logistic regression with ratios and signals 0.783; four gradient boosting settings 0.736 to 0.761; ratios only 0.680. The chosen model was refit on 2012 to 2023 and scored once on the test set.

Full numbers: [`results/RESULTS.md`](results/RESULTS.md).

## How it got here

| Version | Trained on | Tested on | AUC | Record |
|---|---|---|---|---|
| v1 | 8,402 Polish companies (UCI), 8 balance-sheet ratios | 20 UK fintechs, 3-year horizon | 0.57 (0.30 to 0.81) | [`v1/`](v1/) |
| v2 | 178 UK companies, ratios and filing signals | 584 UK companies, 1 to 4 years | 0.68 (0.63 to 0.73); vs Polish model +0.034, not significant | [pre-registration](v2/PREREGISTRATION.md) |
| **v2.1** | **6,167 UK companies**, one-year horizon | **2,021 UK companies** | **0.73 (0.70 to 0.76)**; vs Polish model +0.075, significant | [pre-registration](v2/PREREGISTRATION_v2.1.md) |

v1 asked whether bankruptcy signals learned from established foreign companies transfer to UK startups: on 20 fintechs, no method beat chance. v2 trained on UK data but a £100,000 size floor and a long horizon left only 178 training companies. v2.1, written after the v2 results and before any v2.1 model was fitted, lowered the floor to £10,000, used a one-year horizon, sampled more companies (reusing v2's downloads) and tested on a fresh period. More training data and the filing signals both helped; a more complex model did not.

## Method (v2.1)

| Step | Detail |
|---|---|
| Universe | 174,401 private limited companies incorporated 2008 to 2019 with fintech or software SIC codes (64921, 64922, 64929, 64999, 66110, 66120, 66190, 66220, 66290, 66300, 62012, 63110, 63120), from the Companies House advanced search. |
| Sample | All 1,591 companies in liquidation, administration or receivership, 60,000 dissolved and 15,000 active, drawn with seed 42. |
| Labels | Failed: administration, creditors' voluntary liquidation, compulsory liquidation or receivership starting within 12 months of the accounts being filed. Not failed: no such case within 12 months, with at least 12 months of follow-up. Struck-off companies without a case and members' voluntary liquidations are excluded. |
| Accounts | Balance sheets read from iXBRL filings. Companies with paper-only accounts are dropped (3,726). |
| Filters | Total assets at least £10,000; at least a year old; six of the eight ratios computable. 8,259 companies remain, 980 failed. |
| Features | 8 balance-sheet ratios (X2, X3, X4, X6, X8, X10, X40, X51, as in the Polish dataset), plus filing signals counted from filings before the accounts were filed: days late, previous accounts' days late, share allotments, new charges, directors leaving, late confirmation statements, registered office changes, strike-off warnings, auditor changes, withdrawn strike-offs, cash change, age and accounts type. |
| Splits | By filing date: train 2012 to 2022, validate 2023, test January 2024 to November 2025, used once. |
| Cleaning | Training medians fill gaps; every feature is winsorised at the training 1st and 99th percentiles; rules learnt from training data only. |
| Bands | High is the top 10% of out-of-fold training scores, Medium the next 20%. |
| Explanations | Signed contributions (coefficient times standardised value) summed within groups. A group is named only if it raises the score and one of its features is in the riskiest quarter of training companies. |

## Repository

| Path | Contents |
|---|---|
| `index.html` | The live site, with the v2.1 model embedded |
| `model/` | v2.1 model parameters, scoring engine, lever table, parity test |
| `results/` | v2.1 and v2 results |
| `v2/` | Both pre-registrations, the v2 and v2.1 notebooks, and the model export script |
| `worker/` | Cloudflare Worker for the company-number lookup, with deploy steps |
| `v1/` | The original study: Polish-trained model, notebook, 20 UK fintechs, AI analyst test |
| `assets/` | Logo files |

To reproduce v2.1: open `v2/Runway_v2.1_Notebook.ipynb` in Google Colab, add a free Companies House API key as the secret `CH_API_KEY`, add a cell with `SMOKE_OVERRIDE = False` and choose Runtime > Run all. The download takes about 14 hours at the API's rate limit and resumes after a disconnect.

## Limitations

- **Small companies dominate.** Most training companies file micro-entity or abridged accounts, which leave out lines such as stocks and the profit and loss reserve. The reserve (ratio X6) was missing for most companies and filled with the training median.
- **Public filings only.** The model can't see funding rounds in progress, parent support, client money or anything not yet filed.
- **Counterintuitive weights.** Related ratios overlap, so a few weights take unexpected signs (for example a higher current ratio slightly raises the score). Explanations are grouped to avoid misleading readers, but the scores keep these quirks.
- **Company age has an unexplained positive weight.** Older companies score slightly riskier. This isn't the ratio overlap behind the other odd signs, and it may reflect who is in the sample (companies incorporated 2008 to 2019). It needs testing before any claim is made about it.
- **Two signals never occurred.** Of the six signals added in v2.1, no training company had an auditor change or a withdrawn strike-off in its window, so those inputs have no effect.
- **Test score below validation.** 0.731 on 2024 to 2025 against 0.783 on 2023: conditions change from year to year, and the test score is the honest one.
- **Insolvency dates.** A case starts on the earliest date recorded on it. For a compulsory liquidation that is the date the winding-up petition was presented, which can be weeks or months before the winding-up order. Using the order date instead would move some failures outside the 12-month window.
- **Earliest case only.** Each company is labelled by its earliest insolvency case. A company that had a voluntary arrangement or moratorium first and liquidated later is excluded as an arrangement case rather than counted as a failure. At most 48 sampled companies fall in those case types.
- **Band failure rates depend on the sample.** The sample includes all companies in insolvency and only a sample of the rest, so 14% of test companies failed, against about 1 in 190 companies on the register in England and Wales each year (Insolvency Service, 2025). AUC and the share of failures or survivors in each band don't depend on this; the raw failure rate within a band does, and is much lower in real life.
- **Excluded outcomes.** Companies struck off without an insolvency case (56,729 in the sample) are excluded, though some were quiet failures. Leaving them out probably removes some of the hardest cases, so the AUC may be higher than on all closing companies.
- **Sampling.** Every company currently in liquidation, administration or receivership was included, but only a sample of dissolved and active companies. AUC doesn't depend on how many failures there are, but the failures in the sample lean towards recent ones, whose cases are still open.
- **Timestamps.** Git commit dates can be edited, so [`v2/TIMESTAMPS.md`](v2/TIMESTAMPS.md) lists GitHub's own server-side push times for each pre-registration.

Runway is a research prototype, not financial advice.

## Sources and licences

- Companies House public data API. Contains public sector information licensed under the Open Government Licence v3.0.
- Comparison model (v1): Tomczak, S. (2016). *Polish Companies Bankruptcy* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5F600. Licensed CC BY 4.0. Zięba, M., Tomczak, S. K. and Tomczak, J. M. (2016). Ensemble boosted trees with synthetic features generation in application to bankruptcy prediction. *Expert Systems with Applications*, 58, 93-101.
- Code in this repository is released under the MIT License (see `LICENSE`).

## Author

Lourenço Wang, BSc Management, Warwick Business School. [LinkedIn](https://www.linkedin.com/in/lourencowang)
