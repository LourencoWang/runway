# How good is version 5.1 on the real mix of shops, wholesalers and builders? The plan

Written on 25 December 2026, before any company below was picked, looked up or scored.

## Why
Weighted to the real mix, version 5.1's test gave 0.53 for wholesale and retail and version 5's gave 0.86. `gap.py` shows why neither
settles it. A company that failed years ago is "dissolved" today, and dissolved companies were sampled so thinly that each one counted
for hundreds. In wholesale and retail, 8 dissolved failures carry 97% of the weight behind 0.53 (range 0.28 to 0.83) and 8 others carry
65% of the weight behind 0.86 (range 0.80 to 0.90). This test counts every failure in a stratum equally.

## Companies
- **The register as it stood:** every private company in Companies House's free monthly files of accounts filed electronically in
  October and November 2025, one filing each (the newest year-end if there are two). Outcomes run to 12 months after filing.
- **Never used before:** every version drew its companies in these sectors from those incorporated 2008 to 2019, and took nearly all the
  insolvent ones. So only companies incorporated **before 2008 or from 2020** are used, minus tech companies any version saw, the
  big-company study, the PDF study and the website test. **Limit, stated now:** the answer doesn't cover companies incorporated 2008 to 2019;
  only the forward log (`prospective/`) can test those fairly.
- **Sectors:** wholesale and retail (the question) and construction, by the website's own rule.

## Outcome
- *Insolvent:* a Gazette notice of administration, receivership, creditors' winding-up or winding-up order (2410, 2421, 2441, 2452), by
  company number or, if it prints none, by name, dated after the filing and within 366 days of it, and Companies House also shows
  insolvency. A name match alone never counts for a company still listed as active. Petitions and solvent winding-ups are not failures.
- *Quietly closed:* gone from the register by the 15 December 2026 file with no insolvency (up to two weeks over 12 months).
- *Still going:* everything else, solvent winding-ups included.
- Insolvent on the register but with no dated notice: outcome unknown, left out and counted. Insolvent before filing: left out and counted.

## Sample
Failures are rare, so all outcomes are found first from free bulk files, then companies are drawn at random (SHA-256 order) in five strata:

| Stratum | At most |
|---|---|
| Insolvent, still on the register, wholesale and retail | 140 |
| Insolvent, still on the register, construction | 90 |
| Insolvent and already gone, any sector (sector known only after lookup) | 100 |
| No failure, still on the register: wholesale and retail / construction | 180 / 110 |
| Gone with no insolvency notice, any sector | 420 |

Each company counts (stratum size / number looked up). With 130 failures and 180 going companies the 95% range should be about 0.05 either
side. Quiet closers are about 1 in 20 of the real mix, so 40 to 60 of them are enough for the main figure, but the figure for them alone
will be rough.

## Score
Exactly the website's: its lookup service, `assets/score-core.js` and the models in this commit, on the accounts of October or November 2025 and
the filing record as of that day (the lookup returns earlier accounts that way). Only version 5.1 scores count; companies the site
refuses, or scores with the big-company model, are counted by outcome. One known gap: Gazette petitions before December 2024 aren't in the site's
files, so the petition input can miss some.

## Results, looked at once
**Main:** AUC for wholesale and retail, insolvent against everyone else in the real mix, 95% range from 2,000 resamples of companies
within strata. **Also:** construction; insolvent against still going and against quietly closed; before 2008 and from 2020 separately; share of each
outcome in Low, Medium and High; equity / assets alone on the same companies; largest single weights and effective number of failures.

**Decision, per sector (needs at least 50 scored failures, else undecided):**
- Low end above 0.60: keep the rating.
- Otherwise, estimate 0.60 or more: keep it, labelled experimental.
- Estimate below 0.60: pause it.

## Cost
At most 1,040 companies, one every 12 seconds, one at a time: about 3.5 hours. A lookup is 6 to 11 Companies House requests, and some need a
second one for earlier accounts, so about 9,000 to 12,000 requests, roughly 200 to 275 per 5 minutes of the 600 allowed. It stops by itself if the service
struggles or after 225 minutes; the order is random within strata, so a short run is still fair.

## Amendment 1 (25 December 2026, before any company was picked, looked up or scored)
Companies House has withdrawn its monthly accounts files, so the October and November 2025 lists can't be had. What does exist is closer to
the question: an unaltered copy of its free register file **as it stood on 1 January 2026**, kept by the Internet Archive (all seven parts). Changes:
- **Companies:** private companies active on 1 January 2026 (a strike-off proposal still counts as active), incorporated before 2008 or from 2020, in the
  two sectors by their codes on that day, last accounts made up from 1 April 2024 to 31 December 2025 and not dormant, no insolvency notice before that day.
- **What is scored:** the accounts each company had on file on 1 January 2026, as a visitor would have seen them that day.
- **Outcome:** what happened from 2 January to 25 December 2026, a week short of a year. Insolvent: a notice in that time, same rules. Quietly closed: not
  on the register of December 2026, no insolvency. Still going: the rest.
- **Main figure:** companies whose accounts were filed in the 12 months before 1 January 2026, so the score's one-year window was still open. Older accounts
  are counted apart. Also reported: only accounts filed in the last three months of 2025, closest to how the published test was set up.
- **Strata:** outcome by sector, all known in advance. Wholesale and retail: 200 insolvent, 260 going, 130 quietly closed. Construction: 150, 200, 100.
  At most 1,040 lookups, about 3.5 hours, about 10 Companies House requests each, 250 per 5 minutes.
- Unchanged: exclusions, the limit about 2008 to 2019, scoring code, 95% ranges, the decision rule, one look.

**Result, 26 December 2026.** Wholesale and retail AUC 0.73 (0.68 to 0.78), 171 failures; construction 0.69 (0.62 to 0.75), 129 failures. Both low ends are
above 0.60, so by the bar set beforehand both ratings stay, without the experimental label. Full figures: `result.json`.
