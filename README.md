<p align="center"><img src="assets/runway-wordmark.png" alt="RunwayCheck" width="480"></p>

<p align="center"><b>Spots UK companies heading for insolvency, from their public Companies House filings.</b><br>
<a href="https://runwaycheck.co.uk/">Try it live</a> · <a href="https://runwaycheck.co.uk/accuracy.html">How accurate it is</a> · <a href="results/RESULTS.md">Full results</a></p>

<p align="center"><a href="https://github.com/LourencoWang/runway/actions/workflows/tests.yml"><img src="https://github.com/LourencoWang/runway/actions/workflows/tests.yml/badge.svg" alt="tests"></a> <a href="https://github.com/LourencoWang/runway/actions/workflows/uptime.yml"><img src="https://github.com/LourencoWang/runway/actions/workflows/uptime.yml/badge.svg" alt="uptime"></a></p>

---

## At a glance

- **What it does.** Type a company name or number. RunwayCheck reads the company's latest accounts and filing record from Companies House and rates its risk of insolvency in the 12 months after those accounts: Low, Medium or High, the signals behind the rating, and practical next steps for each.
- **Where it works.** Tech, information and communication, construction, professional services, and wholesale and retail, for companies that file electronic (iXBRL) accounts. Every rated sector is scored by version 5 (tech since 17 December 2026, from its own early fit; the other four since 20 December 2026, from the final run). Version 4 scores a company when its filing lacks the electronic details version 5 needs; wholesale and retail is then not rated.
- **How well it works.** Version 5 (tech): AUC 0.83 (95% range 0.79 to 0.86) on 1,097 tech companies set up 2020 to 2022 that no version had seen; on an ordinary mix of tech companies formed before 2008 or from 2023 it scored 0.79 (0.71 to 0.85). Version 5 (final run, 5,378 test companies): construction 0.78 (0.76 to 0.81), wholesale and retail 0.79 (0.77 to 0.82), professional services 0.85 (0.82 to 0.87), information and communication 0.91 (0.87 to 0.94, only 33 failures). The choice of the version without Bank Rate was settled after these results (amendment 6 in `v5/PREREGISTRATION_v5.md`). Version 4: tested once on 5,578 companies it had never seen (accounts filed January 2024 to November 2025): AUC 0.77 for tech, 0.70 for information and communication, 0.70 for professional services and 0.66 for construction. Wholesale and retail scored 0.60 with version 4, below the bar set before the test, so version 4 doesn't rate it. The first test of the tech model, on 2,021 fresh companies, scored 0.73 (95% CI 0.70 to 0.76).
- **Why the numbers can be trusted.** Every version's rules were committed to GitHub before its data was downloaded or any model was fitted. Each headline result comes from a test group the model hadn't learned from; where a group had been used before (version 4's tech row), the results say so.
- **How it runs.** The model runs in the visitor's browser, so typed figures never leave it. A parity test checks every input, score and per-input explanation (TreeSHAP) against Python on 400 companies.

## Built with

Python (pandas, LightGBM, scikit-learn) for data and modelling, on Google Colab and Kaggle; Optuna and MLflow for tuning experiments; plain JavaScript for the site, the model and its explanations in the browser; a Cloudflare Worker for the Companies House lookup; Supabase for an anonymous usage log; GitHub Pages for hosting and GitHub Actions for tests, uptime checks and free data archives; Playwright for browser tests.

## Proof

Everything below can be checked in this repository.

- **Reads the accounts correctly.** On 3,000 real filings, 99.1% of balance sheets read by RunwayCheck add up exactly (88.6%
  before the latest fixes). 72 real problem filings are kept as tests that both readers must pass.
  [Reader audit](results/reader_audit.md)
- **Tested on companies it never saw.** Version 4's results by sector, and the first tech-only test, are in
  [`results/RESULTS.md`](results/RESULTS.md) and summarised on the [accuracy page](https://runwaycheck.co.uk/accuracy.html).
- **Plans written before results.** Each version's rules were committed to GitHub before its data was downloaded or any
  model was fitted: [v2.1](v2/PREREGISTRATION_v2.1.md) (6 Dec 2026, 02:07 UTC), [v3](v3/PREREGISTRATION_v3.md)
  (7 Dec, 15:44 UTC), [v4](v4/PREREGISTRATION_v4.md) (8 Dec, 15:03 UTC), [v5](v5/PREREGISTRATION_v5.md) (12 Dec, 13:22 UTC).
  Commit times are in the GitHub history.
- **Negative results reported.** v3's extra signals (funding, backers, directors, grants) did not improve on v2.1, and
  public-sector contracts added nothing in a v5 study ([contracts study](results/contracts_study.md)).
- **Checked on every change.** Each push runs the parity test, both accounts readers and the live check page in a
  headless browser, which must reproduce known scores ([tests workflow](.github/workflows/tests.yml)).
- **Checked by outside reviewers.** Their bug reports (stale figures, impossible inputs, a missed reserve figure) were
  reproduced, fixed and turned into tests: `tests/`.

## What it does

1. **A risk band** (Low, Medium or High) for insolvency within 12 months, against the companies RunwayCheck learned from in the same sector: High is the riskiest 10%, Medium the next 20%.
2. **What's driving it**: per-input contributions (TreeSHAP), grouped into plain signals such as filing late, leadership changes or negative working capital.
3. **Practical steps** for each signal, from a fixed, reviewable lever table.
4. **Balance-sheet warnings** for negative equity, a going concern warning and a short cash runway, kept separate from the model.
5. **Context**: how accurate the model is for that sector, and how often companies in the sector actually become insolvent each year.

Scoring runs in the browser, and nothing a visitor types is sent anywhere. The optional company lookup (`worker/`) fills the form from Companies House through a small Cloudflare Worker that holds the API key: the filing record from the filing history, and the balance sheet from tagged accounts, read with the same rules as the training data. A portfolio check scores up to 20 companies at once.

## Version 5

Version 5 adds companies of every status (including those that closed without insolvency), staff numbers, tax owed, year-on-year trends and filing habits. (Going-concern warnings and petitions were offered to the model too, but it barely uses them; the site shows them as separate warnings.) For tech it passed its [pre-registered](v5/PREREGISTRATION_v5.md) test on fresh companies and went live on 17 December 2026; the other sectors move only if they pass the same test. Studies so far: [calibration and real-world failure rates](results/calibration_study.md), [model ideas](results/model_ideas_study.md), [public contracts](results/contracts_study.md).

## Earlier versions

Version 2.1 was the first UK-trained model and the first that beat the original Polish-trained model. Its results and
method are below.

### v2.1 results

AUC is the chance the model ranks a random failed company above a random survivor (0.5 is a coin flip). Intervals are 95% stratified bootstrap intervals (2,000 resamples); differences use a paired bootstrap on the same companies.

**Primary: insolvency within 12 months, test set of 2,021 companies (275 failed)**

| Model | AUC | 95% CI |
|---|---|---|
| **RunwayCheck v2.1** (logistic regression, ratios and filing signals) | **0.731** | 0.700 to 0.762 |
| v1 model, trained on Polish companies | 0.655 | 0.618 to 0.692 |

| Comparison | Difference | 95% CI | |
|---|---|---|---|
| v2.1 minus Polish model | +0.075 | +0.035 to +0.119 | significant |
| v2.1 minus the same model on balance-sheet ratios only | +0.041 | +0.006 to +0.076 | significant |
| The six new v2.1 signals (chosen model with vs without them) | -0.002 | -0.012 to +0.008 | not significant |

**Secondary: insolvency within 24 months** (1,030 companies, 164 failed): v2.1 **0.780** (0.743 to 0.817), Polish model 0.710 (0.667 to 0.753).

**Model choice, on accounts filed in 2023 (1,158 companies, 140 failed):** logistic regression with ratios and signals 0.783; four gradient boosting settings 0.736 to 0.761; ratios only 0.680. The chosen model was refit on 2012 to 2023 and scored once on the test set.

Full numbers: [`results/RESULTS.md`](results/RESULTS.md).

### How it got here

| Version | Trained on | Tested on | AUC | Record |
|---|---|---|---|---|
| v1 | 8,402 Polish companies (UCI), 8 balance-sheet ratios | 20 UK fintechs, 3-year horizon | 0.57 (0.30 to 0.81) | [`v1/`](v1/) |
| v2 | 178 UK companies, ratios and filing signals | 584 UK companies, 1 to 4 years | 0.68 (0.63 to 0.73); vs Polish model +0.034, not significant | [pre-registration](v2/PREREGISTRATION.md) |
| **v2.1** | **6,167 UK companies**, one-year horizon | **2,021 UK companies** | **0.73 (0.70 to 0.76)**; vs Polish model +0.075, significant | [pre-registration](v2/PREREGISTRATION_v2.1.md) |

v1 asked whether bankruptcy signals learned from established foreign companies transfer to UK startups: on 20 fintechs, no method beat chance. v2 trained on UK data but a £100,000 size floor and a long horizon left only 178 training companies. v2.1, written after the v2 results and before any v2.1 model was fitted, lowered the floor to £10,000, used a one-year horizon, sampled more companies (reusing v2's downloads) and tested on a fresh period. More training data and the filing signals both helped; a more complex model did not.

### Method (v2.1)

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
| `index.html`, `check.html`, `accuracy.html` | The live site: homepage, the checker, and how accurate it is |
| `model/` | The v4 model and lever cards, the browser scoring engine (with TreeSHAP) and its parity test |
| `results/` | Results of every version, the reader audit and the v5 studies |
| `v5/` | Version 5 in progress: pre-registration, data collection, tuning and studies |
| `v4/` | Version 4: pre-registration, pipeline and site export |
| `v3/`, `v2/` | Earlier pre-registrations, notebooks and export scripts |
| `tests/` | Reader, parity, deadline and browser tests |
| `.github/workflows/` | Tests on every push, uptime checks, and free daily, weekly and monthly data archives |
| `worker/` | Cloudflare Worker for the company-number lookup, with deploy steps |
| `v1/` | The original study: Polish-trained model, notebook, 20 UK fintechs, AI analyst test |
| `assets/` | Logo files |

To reproduce v2.1: open `v2/Runway_v2.1_Notebook.ipynb` in Google Colab, add a free Companies House API key as the secret `CH_API_KEY`, add a cell with `SMOKE_OVERRIDE = False` and choose Runtime > Run all. The download takes about 14 hours at the API's rate limit and resumes after a disconnect.

## Limitations (v2.1)

The current model's limits are on the [accuracy page](https://runwaycheck.co.uk/accuracy.html).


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

RunwayCheck is not financial advice.

## Sources and licences

- Companies House public data API. Contains public sector information licensed under the Open Government Licence v3.0.
- Comparison model (v1): Tomczak, S. (2016). *Polish Companies Bankruptcy* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5F600. Licensed CC BY 4.0. Zięba, M., Tomczak, S. K. and Tomczak, J. M. (2016). Ensemble boosted trees with synthetic features generation in application to bankruptcy prediction. *Expert Systems with Applications*, 58, 93-101.
- Code in this repository is released under the MIT License (see `LICENSE`).

## Author

Lourenço Wang, BSc Management, Warwick Business School. [LinkedIn](https://www.linkedin.com/in/lourencowang)
