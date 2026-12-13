# Can Runway's score be read as a percentage? (study, 14 December 2026)

Study only: nothing on the website changed. Script: `v5/calibration_study.py`. Data: v4's companies filed 2012 to 2022
(model fitted) and 2023 (scored, 2,712 companies, 647 failed). The 2024 to 2025 test companies were not touched.

## Findings

1. **The raw score is not a probability, as the site already says.** Ranked into tenths, the scores run well above the
   real failure rates in the sample: the top tenth averages 0.85 against 50% failing, the bottom tenth 0.06 against 1.8%.
   AUC on these companies: 0.768.

   | Tenth of scores | Mean score | Failed in the sample |
   |---|---|---|
   | 1 | 0.063 | 1.8% |
   | 2 | 0.131 | 3.3% |
   | 3 | 0.233 | 8.1% |
   | 4 | 0.366 | 11.1% |
   | 5 | 0.484 | 20.3% |
   | 6 | 0.579 | 28.4% |
   | 7 | 0.655 | 28.4% |
   | 8 | 0.716 | 38.7% |
   | 9 | 0.776 | 48.0% |
   | 10 | 0.850 | 50.4% |

2. **A simple correction fixes the sample percentages.** Isotonic calibration fitted on one half of the 2023 companies
   (split by a hash of the company number) and checked on the other half cut the average gap between predicted and real
   rates from 0.245 to 0.049. Ranking is almost unchanged (AUC 0.755 to 0.752, because isotonic calibration creates ties).

3. **Real-world percentages need an assumed base rate.** The sample over-represents failures (14% of training companies
   against roughly 0.5% to 1% of companies on the register each year), so sample rates must be shifted to the population.
   With the standard prior-shift formula, the site's bands correspond to roughly:

   | Band | Failed in the 2023 sample | If 0.5% fail a year | If 1% fail a year |
   |---|---|---|---|
   | Low | 10% | about 1 in 302 | about 1 in 151 |
   | Medium | 32% | about 1 in 72 | about 1 in 36 |
   | High | 44% | about 1 in 43 | about 1 in 22 |

   These are estimates: they depend on the assumed base rate, on 2023 having more failures in the sample (24%) than the
   training years (14%), and on the sample design. They should not be published as precise figures.

## Recommendation

Keep the site's wording ("a ranking, not a chance of failing"). If a percentage is wanted, show a range such as
"roughly 1 in 20 to 1 in 45 companies in the High band fail within a year", fitted on the v5 data with its own known
sampling rates, and check it on v5's pre-registered test before it goes live.
