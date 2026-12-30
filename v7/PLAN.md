# Version 7: a week of outside training, then one exam

Written 28 December 2026, before any version 7 company was drawn or any version 7 model fitted.

**Aim.** Rank failures better than the live models (v5 and v5.1; the big-company model is not touched), above all on an ordinary mix of companies.

**New companies** (`collect.py`, Kaggle). Private limited companies in the five sectors that no version has sampled: formed 1990 to 2007,
formed 2008 to 2019 (what is left), and formed 2020 to 2023. Drawn in equal blocks of 6 insolvent, 4 dissolved and 5 active for every
sector and age group, so stopping early leaves the mix unchanged and age can't give the answer away. The share drawn is saved for weighting.
Accounts, label and dates as in v5: up to 3 sets filed 2014 to 30 November 2025, failure = insolvency starting within 12 months of filing.

**The locked box.** 3 in 10 new companies, chosen by a hash of the company number. `search.py` drops them before anything else and prints only how
many there are. They are scored once, by `final.py`, after the model is frozen.

**Search** (`search.py`). Scored only by backtest: for each year from 2019 to 2023, learn from accounts filed at least 12 months before that
year began (so every outcome used was already known), leaving out every company in the year being scored. The score is the average AUC
inside each sector and year, half on the study mix, half weighted to the register. Pooled AUC is not used: it rewards knowing the year.
A new clue group stays only if it helps by more than chance would (z over 1.5) and again on a second set of seeds. Accounts filed in 2024 and
2025 from the companies v5 and v5.1 were tested on are shown as a check, never used to choose.

**Clues.** Only what was public on the filing day: filing history dated up to then, the accounts themselves, Gazette notices published before then.
Nothing from a company's present state.

**Leak checks, every run.** Shuffled answers must score about 0.5; no company on both sides; no training outcome later than the year scored;
a model given only how a company was sampled and what is missing must score near 0.5, and is reported; any single clue over 0.80 is reported;
adding filings dated after the accounts must not change a single clue.

**Exam rule.** v7 replaces a sector's live model if, in the locked box, it has at least 50 failures, its AUC minus the live model's is above zero at
the 95% low end across all sectors together, it is not more than 0.01 worse in that sector, and it is not worse on the register mix. The result is
published whatever it is. Lourenço decides before it goes live.

**Added 28 December 2026, before the locked box was opened: the score itself.** Ranking well isn't enough; a higher score should also mean a higher real chance of failing.
The exam also reports, for the live and new models, the real failure rate at ten steps from the lowest scores to the highest, on the register mix. This is reported, not part of the
pass rule. If v7 passes, its Low, Medium and Higher levels are set from the open companies' real failure rates, and the rate behind each level is shown on the accuracy page.

**Added 29 December 2026, before the locked box was opened: two more kinds of clue.**
1. *Lenders.* Who holds the company's charges, how many, how new, and how other companies with the same lenders did, counting only outcomes known a year before the filing.
2. *The live score* (`live.py`). Today a score is fixed on the day the accounts are filed. The live score is worked out again on later days from what has been filed since: overdue
accounts, directors leaving, new charges, strike-off notices, petitions. The question on each day is whether the company fails in the 12 months after that day. It is judged against the
filing-day score on the same companies and the same days, by the same backtest and leak checks. In the exam it is scored once on the locked companies on the same days, and replaces the
filing-day score only if its gain is above zero at the 95% low end on both the study mix and the register mix. Insolvency filings are never used as clues.

**Added 30 December 2026, before the locked box was opened: failures spreading** (group `p`). Whether a corporate owner or corporate director named in the company's filings had already had an
insolvency notice in The Gazette by the filing day (matched by name), and how many companies with the same activity code had one in the 12 months before, per 1,000 on the register and
against the year before. Area is left out: Companies House shows today's address, which for a failed company is often its insolvency practitioner's.

**Changed 30 December 2026: the shuffle check is the average of eight shuffles.** Session 3 stopped itself because its one shuffle scored 0.43 (limit: within 0.04 of 0.50; earlier sessions 0.48,
0.50 and 0.48). A leak would push it above 0.50, not below, and one shuffle is noisy because it is marked against the real answers. The limit is unchanged and now applies to the average; every
shuffle is printed.

**Result, same day.** On the real data the eight shuffles averaged 0.465 (0.41 to 0.50): inside the limit, but below 0.50 every time, so not only noise. Likely cause, not yet shown: a model
trained on shuffled answers still learns which sectors and years had more failures in the sample, and marking it against the real answers picks that up. The same check marked against the shuffled
answers (`live.py`) gives 0.50. A leak would show above 0.50. To be looked into before the exam.
