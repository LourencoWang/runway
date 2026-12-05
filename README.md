<p align="center"><img src="assets/runway-wordmark.png" alt="Runway" width="480"></p>

<p align="center"><b>A balance-sheet distress check for UK startups, and an honest test of whether it works.</b><br>
<a href="https://lourencowang.github.io/runway/">Try it live</a></p>

---

## What it is

Runway takes the figures from a startup's balance sheet and returns:

1. **A risk band** (Low, Medium or High) from a logistic regression trained on 8,402 companies.
2. **Up to three distress drivers**, the groups of ratios pushing the score up.
3. **Survival levers** for each driver, from a fixed, reviewable rule table.
4. **Rule warnings** for short cash runway, a going concern warning and negative equity, kept separate from the model.

Everything runs in the browser. Nothing a visitor types is sent anywhere.

## The research question

> Do bankruptcy signals learned from established companies carry over to UK fintech startups?

The model was trained on the UCI Polish bankruptcy dataset (3-year file) and tested once on 20 UK fintechs: 10 that entered administration or insolvent liquidation, and 10 survivors matched by subsector, age and size, all checked on Companies House.

## Results

AUC is the chance a method ranks a random failed company above a random survivor (0.5 is a coin flip). Intervals are 95% stratified bootstrap intervals (2,000 resamples).

| Method | Test set | AUC | 95% CI |
|---|---|---|---|
| Logistic regression | 2,101 held-out Polish companies | 0.70 | 0.65 to 0.76 |
| Logistic regression | 20 UK fintechs | 0.57 | 0.30 to 0.81 |
| Modified Altman Z'' (no EBIT term) | 20 UK fintechs | 0.60 | 0.34 to 0.84 |
| AI reading the anonymised accounts | 20 UK fintechs | 0.44 | 0.19 to 0.70 |
| Same AI, going-concern line removed | 20 UK fintechs | 0.53 | 0.27 to 0.78 |

**Finding:** the signal largely fails to transfer. On UK startups no method beats chance, and none differs significantly from the others. Three years before failure, a startup's balance sheet does not show what decided most outcomes in this sample: whether new funding or parent support kept arriving.

The real Altman Z'' could only be computed for the 5 companies that file a profit and loss account (1 failure, 4 survivors), so it is reported descriptively in the notebook, with no AUC claimed.

## Method

| Step | Detail |
|---|---|
| Training data | UCI Polish companies, `3year.arff` only (10,503 companies, 495 bankrupt). 80/20 stratified split, seed 42. |
| Features | 8 balance-sheet ratios that small UK accounts show: X2, X3, X4, X6, X8, X10, X40, X51. Size (X29) excluded. |
| Cleaning | Infinite values treated as missing; missing values filled with training medians; each ratio winsorised at the training 1st and 99th percentiles. |
| Model choice | Logistic regression (CV AUC 0.68) beat random forest (0.64) and gradient boosting (0.63) in 5-fold cross-validation on the training set only. |
| Threshold and bands | Recall threshold from Youden's J on out-of-fold training scores. Display bands: top 10% of training scores High, next 20% Medium. |
| Explanations | SHAP values summed within driver groups (liquidity, leverage, short-term debt, track record). A driver is named only if its group raises the score and the company's ratio is in the worst quarter of training companies. This avoids misleading single-ratio explanations from correlated features. |
| UK sample | Failure = administration, compulsory or creditors' voluntary liquidation, or dissolution with creditors unpaid. Accounts 3 to 4 years before failure; survivors still trading 3 years after their accounts. Matching levels and robustness checks in `results/`. |
| AI test | Each company scored by a fresh, isolated model session with zero tool access, given only anonymised figures under a random code. None recognised its company. |

## Repository

| Path | Contents |
|---|---|
| `index.html` | The live site, with the model embedded |
| `notebook/` | Colab notebook: training, testing, SHAP drivers, robustness checks |
| `model/` | Trained model (`.joblib`), exported parameters, lever table, scoring engine |
| `data/` | The 20 UK companies (anonymised as F01 to S10) and the matching table |
| `results/` | Per-company results, model comparison, robustness checks, run settings |
| `ai/` | The exact AI prompts, the code key and every score |
| `assets/` | Logo files |

To reproduce: open `notebook/Runway_Model_Notebook.ipynb` in Google Colab and choose Runtime > Run all. It downloads the Polish data from UCI and reads the UK companies from the project's data template (or, with `UK_SOURCE = "csv"`, from its Ratios and Matching tabs exported as CSV). The raw balance-sheet lines for all 20 companies are in `data/`.

## Limitations

- 20 UK companies is a small test set; every UK interval is wide.
- The training data is older, mostly non-tech Polish companies.
- Burn is measured as the fall in cash over a year, which a funding round hides.
- Payment firms can hold client money on their balance sheets, which distorts liquidity and leverage ratios.
- Because related ratios overlap, a few individual weights take counterintuitive signs (for example equity / liabilities has a small positive weight), so a debt-free company can score marginally higher than the same company with some debt. Explanations are grouped to avoid misleading readers, but the scores themselves keep this quirk.

Runway is a research prototype, not financial advice.

## Sources and licences

- Tomczak, S. (2016). *Polish Companies Bankruptcy* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5F600. Licensed CC BY 4.0.
- Zięba, M., Tomczak, S. K. and Tomczak, J. M. (2016). Ensemble boosted trees with synthetic features generation in application to bankruptcy prediction. *Expert Systems with Applications*, 58, 93-101.
- UK company figures are taken from public Companies House filings.
- Code in this repository is released under the MIT License (see `LICENSE`).

## Author

Lourenço Wang, BSc Management, Warwick Business School. [LinkedIn](https://www.linkedin.com/in/lourencowang)
