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

## Update: measured base rates (14 December 2026)

`v5/base_rates.py` (run monthly by the `base-rates` GitHub Action, output on the `reference-data` release) counts, for each
sector, companies with a qualifying Gazette insolvency notice in the 12 months to November 2026 against companies on the
register (snapshot of 13 December 2026). Members' voluntary liquidations are excluded.

| Sector | Active companies | With an insolvency notice | Measured rate |
|---|---|---|---|
| Tech | 215,563 | 390 | 1 in 554 |
| Information and communication | 333,885 | 693 | 1 in 483 |
| Professional services | 660,000 | 1,265 | 1 in 523 |
| Construction | 499,324 | 2,422 | 1 in 207 |
| Wholesale and retail | 675,544 | 2,162 | 1 in 313 |

These are lower bounds: only about half of Gazette notices print a company number, so the true rates are likely up to
about twice as high, roughly 0.2% to 0.4% a year outside construction and 0.5% to 1% in construction. Both are below the
0.5% to 1% assumed above, so the band odds are lower still, for example (pooled bands, prior shift as above):

| Band | Base rate 0.2% | Base rate 0.4% | Base rate 0.8% |
|---|---|---|---|
| Low | 1 in 758 | 1 in 379 | 1 in 189 |
| Medium | 1 in 179 | 1 in 90 | 1 in 45 |
| High | 1 in 107 | 1 in 54 | 1 in 27 |

So even a High score usually means a few percent a year at most. This supports the site's wording that most High-rated
companies survive.
