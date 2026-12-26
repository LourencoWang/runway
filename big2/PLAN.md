# Big companies, second model: the plan, written before any new data was collected (25 December 2026)

**Why.** The first model (`big/PLAN.md`) was partly trained on group accounts where the reader picked the parent company's own page, it was
never trained or tested on accounts over a year old, and a company's score can jump when its assets cross £7.5 million, because a
different model takes over. This is a new model with a new test. Known beforehand: the first study's results, and a review that found
the age of the accounts adds about 0.03 to 0.07 on practice, probably flattered (see "Going").

## Companies
From the Companies House register file of December 2026 (the first study's file). Same accounts types and industries as `big/PLAN.md`.
- **Failed** (unchanged): a first notice in The Gazette of administrators, receivers, a creditors' winding-up or a winding-up order, from
  1 January 2025. Not a petition alone, not a solvent winding-up. Incorporated at least two years before the notice.
- **Going**: on the register as Active, *including* those with a strike-off proposed, and with none of those four notices. A petition
  that led to none of them counts as going. No condition on how recent their latest accounts are. (The first study required accounts
  made up to 2025 or later, which left out companies that had stopped filing and flattered both days to file and age.)
- No lower limit on how old the last accounts are, for either side.
- **Scoring date**: the day of the failed company's first notice, for it and its matches. Only accounts filed before that day are used, the newest.
- **Matching**: three going companies per failed one, same accounts type and first digit of industry, by hash order, none used twice.

**Fresh test.** Failed companies whose hash rank comes after the last one the first study took (it took the 600 lowest of 844). This is
the same random share of any failures found since. Left out, for failed and going alike: every company in either collection of the first
study (opened or not), every company in the site test of 24 December 2026, and likely sisters of a first-study company:
the same first two words of the name (after dropping words like "the"), or the same first word and postcode, or, for failed ones,
the same notice day, year-end and filing day. Fresh companies are used for nothing but the test.

**Training.** The first study's practice and test groups together (both have been opened). Group accounts
are read again with the corrected reader, on the same scoring date. If that reader doesn't confirm the page as the whole group's, a company
with GROUP accounts is left out and counted, in training and in the test. *Repair*: for each first-study set the
three matches are drawn again without the 2025 rule; matches that rule had shut out are collected and join the training set.

## Inputs
The 15 of the first model, unchanged, all of which the site has. One may be added: **age**, days from the year-end to the scoring date
(on the site: to today). Nothing else will be tried on this data.

## Candidates, all the first model's ridge regression on ranked inputs
- A: 15 inputs, trained only on accounts filed in the year before the scoring date (the present design).
- B: 15 inputs, trained on accounts of any age.
- C: B plus age.
- D: short list plus age: equity, liabilities, built-up profit, current ratio, cash / short-term debt, profit, days to file, age.
- E: C, trained only on companies with assets of £4 million or more.

**Choosing.** Cross-validation, 5 folds, repeated 5 times, matched sets and sisters kept together, scored on companies with £7.5 million or more
and accounts of any age. Highest AUC wins, but D wins if within 0.005 of the best (simpler), then C over E. Reported too: accounts
under a year old, over a year old, non-group, group on a consolidated page, £4 to £7.5 million. The choice is made on stored data now and
made again by the same rule, in code, on the corrected training data; what wins there is tested.

## The £7.5 million line
Between £4 million and £7.5 million both models are used. Each score is turned into a position: 0 to 1 within Low, 1 to 2 within Medium,
2 to 3 within High, in proportion between that model's own cut-offs. Position = w x big + (1 - w) x small, where w rises from 0 at
£4 million to 1 at £7.5 million in step with the logarithm of assets. The cut-offs move the same way, and the number shown is the
position turned back into a score with them. So nothing jumps at either end. Where the small-company model can't score the company, the
big-company model alone is used down to £4 million, or none if it fails the condition below.
Judged by: (1) with every ratio held still and assets moved from £3 million to £12 million in 1% steps, no step moves the position
by more than 0.10 of a level; (2) on the fresh companies of £4 to £7.5 million, the big model's low end of the 95% range is above 0.60
with at least 20 failed. If (2) isn't met the big model isn't used below £7.5 million on its own, and the zone may only be used as
smoothing between the two models. The blend's own accuracy can only be approximated here (older small-company model,
no filing history), so it is reported, not judged.

## The test, opened once
Main group: fresh companies, assets of £7.5 million or more, accounts of any age. Ranges are 95%, from resampling matched sets.
**The new model replaces the live one only if all hold:**
1. at least 40 failed companies;
2. the low end of the AUC range is above 0.70;
3. its AUC is higher than the live model's (`big-1`, same companies, same figures), and the low end of the difference is above -0.02;
4. on accounts filed in the year before the scoring date, its AUC is no more than 0.02 below the live model's;
5. on accounts filed earlier than that, if at least 15 failed: AUC above 0.65. Otherwise, or if it misses, accounts over a year old
   stay flagged as out of date and unscored by this model.
If 1 to 3 or 4 fail, the live model stays. The result is published either way.
**Also reported, not judged:** equity / assets alone; age alone; groups and non-groups; over £27 million; shares in each level with cut-offs
fixed on training (High: riskiest 10% of going companies of £7.5 million or more by cross-validation; Medium: next 20%); counts left out by reason and side.

## What it can't show
The real chance of failing (failed companies are far over-represented). Companies the reader refuses. Failed or going companies already
gone from the register in December 2026. Failures from the same two years as training, so not a test on a later period.

**Notes on the collection (25 December 2026, no result seen).** The register file in use when the list was made was dated 25 December 2026, not the
one the first study used. 1,029 failures were found in all, 298 beyond the first study's cut; 34 had been seen before and 48 were likely
sisters, leaving 216 failed and 648 going fresh companies. 50 of those 648 would have been shut out by the first study's rules. The repair adds 124
going companies to training in place of 124 others. The reader is a pinned copy of branch swarm-reader at 5668706 (`big2/reader.js`).

**Practice (stored data; group accounts only where the page was already the group's).** AUC on companies of £7.5 million or more, accounts of any age,
249 failed and 794 going: A 0.812 (0.780 to 0.845), B 0.814, C 0.873, D 0.869 (0.845 to 0.894), E 0.871. The rule picks D, the short list plus
age. D less A: 0.057 (0.033 to 0.080), but only 0.034 (-0.003 to 0.072) for notices in 2025, where the first study's 2025 rule flattered age less.
The repair above and the fresh test will show how much of it is real.

**Amendment, 26 December 2026, before the test was opened.** The pages were collected with the reader at 5668706. Later fixes to it (first-year
accounts repeated this year's figures as last year's; millions written over two lines; "total equity and liabilities" read as equity)
are now live, so `big2/reader.js` is the live reader (main, 280f254) and every stored page, training and fresh, is parsed again with it.

**To open the test, once:** `bash big2/open_test.sh` (it makes the choice again by the plan's rule on the corrected data, locks it, then scores).

## Result (26 December 2026, test opened once)
| Fresh companies, £7.5 million or more | New model | Live model (big-1) | Difference |
|---|---|---|---|
| Any age of accounts, 87 failed, 285 going | **0.910** (0.872 to 0.945) | 0.861 (0.824 to 0.900) | 0.049 (0.021 to 0.077) |
| Filed in the last year, 44 failed, 270 going | 0.878 (0.813 to 0.931) | 0.880 (0.827 to 0.928) | -0.002 (-0.033 to 0.028) |
| Groups, 20 failed, 87 going | 0.922 (0.850 to 0.976) | 0.849 (0.768 to 0.925) | 0.073 (0.011 to 0.140) |

All five conditions and both conditions for the £7.5 million line are met. The rule chose C (15 inputs plus age). In cross-validation on the
training companies it scored lower: 0.80 to 0.86 by group. **All of the gain comes from knowing how old the accounts are**: age alone scores 0.856,
and on accounts filed in the last year the new model is no better than the live one. 43 of the 87 failed companies, but only 15 of
the 285 going ones, had accounts filed over a year before.
