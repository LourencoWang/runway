# Common-sense rules and a blended model (study, 14 December 2026)

Study only: nothing on the website changed. Script: `v5/model_ideas_study.py`. Data: v4's companies filed 2012 to 2022
(fitted) and 2023 (scored: 2,712 companies, 647 failed), with phase 1 inputs and without Bank Rate. The test companies
were not touched. Intervals are 95% paired bootstrap intervals (1,000 resamples).

| Model | AUC, 2023 | Change against the plain model |
|---|---|---|
| Plain LightGBM (as planned for v5) | 0.794 | |
| With common-sense rules (monotone constraints) | 0.795 | +0.000 (-0.003 to +0.003) |
| Logistic regression alone | 0.785 | -0.009 (-0.021 to +0.002) |
| Half tree model, half logistic (by rank) | 0.798 | +0.003 (-0.003 to +0.009) |
| Three quarters tree model, one quarter logistic | 0.798 | +0.004 (+0.001 to +0.007) |

**Common-sense rules** force risk to rise with filing lateness, leverage, late confirmation statements, strike-off notices
and director resignations, and to fall with equity and liquidity. They cost nothing in accuracy, and they guarantee the
site never tells a founder that filing later lowered their risk.

**Blending in a simple logistic model** gives a small but consistent gain.

## Recommendation for v5

Both changes are cheap. Because the v5 plan is pre-registered, adding them must be written as an amendment to
`v5/PREREGISTRATION_v5.md` before any v5 test is run, with the plain model kept as the comparison.
