# Big companies: the plan, written before any data was collected (23 December 2026)

**Question.** Can accounts filed as a PDF rank big UK companies by how likely they are to become insolvent soon? The live models
learned from small companies and don't score a PDF company with more than £27 million of assets.

**Companies.** From Companies House's free register file of December 2026: last accounts of type FULL, GROUP or MEDIUM, made up on or
after 31 March 2025, in any industry except finance and insurance (SIC 64 to 66), property (68), public bodies, charities and
membership bodies (84, 94), and dormant or non-trading (74990, 98000, 99999).
- *Failed*: a first insolvency notice in The Gazette (administrators, receivers, creditors' winding-up, winding-up order; not a
  petition alone, not a solvent winding-up) dated after these accounts were filed.
- *Going*: status Active with no notice of any kind. Up to 5 for each failed company, drawn by hash order, with the same accounts
  type, the same month of accounts and the same broad industry (first SIC digit group). Because both have the same accounts month and
  the going company is still going today, the date can't give the answer away.
- The start date matters: a healthy company with older accounts than this would be late, which would flatter the test.

**Figures.** Read from the PDF by the website's reader; companies it can't read are left out and counted. "Big" means total assets of
£7.5 million or more (the current limit for a small company's balance sheet). Smaller ones are kept for training only.

**Inputs, fixed now.** Log total assets; liabilities / assets; equity / assets; current ratio (log); cash / short-term debt; cash /
assets; accumulated profit / assets; working capital / assets; short-term debt / assets; change in cash / assets; change in equity /
assets; change in total assets; days from year-end to filing. Profit / assets and turnover / assets are added only if they can be read
for at least half the companies.

**Model.** One ridge logistic regression on the inputs (ranked, missing set to the middle with a flag), strength chosen inside training.
A small LightGBM is reported beside it for comparison only.

**Test.** One in three companies, by hash of the number, matched sets kept together, is never used for training. Scored once.
**It is offered for the site only if**, on big companies in that test: at least 40 failed; the low end of the 95% range of AUC (from
resampling matched sets) is above 0.60; and it beats equity / assets on its own. Otherwise big companies stay unscored, and the
result is still published.

**What it can't show.** The real chance of failing: failed companies are far more common here than in life. Any score would be a ranking.
Nothing goes on the website without the owner seeing it first.

**Amendment 1 (23 December 2026, before any accounts were read for the test).** Matching notices by company number alone found only 62
failed companies. Notices that give no number are now matched on the company's present or previous name, and accounts of type
"audit exemption subsidiary" are included. If the test still holds fewer than 40 big failed companies, the rule above stands: no big
company is scored, and the result is reported as a first look only.

**Result of the first collection (23 December 2026).** 84 failed and 396 going companies were read, only 15 of the failed ones big and in
the test. Under the rule above that is too few, so the test was not opened. Practice group only: AUC 0.72 for the model on big
companies (22 failed), 0.82 for equity / assets alone.

**Amendment 2 (23 December 2026, test still unopened).** The lookup service can now fetch the accounts a company had on file at an earlier
date. So: failures come from January 2025 onwards (a random 600 by hash), the accounts used are the newest filed **before the first
insolvency notice**, and each failed company gets 3 going companies of the same accounts type and industry, judged on the newest
accounts *they* had filed before **that same date**. Only accounts filed in the 12 months before that date count, for both. Going
companies are Active today with no notice. This replaces matching on the month of accounts. The start date for accounts no longer
applies. Inputs, test split (by the same hash), and the rule for offering it are unchanged, and because equity / assets alone did so well in
practice, a second candidate is fixed now: the same ridge model using only equity / assets, liabilities / assets, accumulated
profit / assets, current ratio and cash / short-term debt. Whichever of the two does better in cross-validation on practice is the one
tested, once.

**Choice, locked before the test was opened (23 December 2026).** Practice group: 205 failed and 803 going companies used (116 and 506 of
them big). Left out: 122 failed and 90 going whose newest accounts were over a year old at that date, 68 and 291 whose PDF the reader refused.
Profit before tax and turnover were read for 75% and 71%, so both are inputs. Cross-validated AUC on big companies: full model 0.80
(0.76 to 0.84), five ratios 0.74 (0.69 to 0.79), equity / assets alone 0.74. **The full model is the one tested.** The test holds 53
big failed companies. "Beats equity / assets" means a higher AUC on the test; the 95% range of the difference is reported beside it.
Code: `features.js`, `fit.py`.

## Result (23 December 2026, test opened once)

| Big companies in the test | AUC (95% range) |
|---|---|
| Full model | **0.88** (0.83 to 0.93) |
| Equity / assets alone | 0.73 (0.65 to 0.80) |
| Difference | 0.15 (0.09 to 0.22) |

53 failed and 286 going. **All three conditions are met.** The test came out better than cross-validation on practice (0.80, 0.76 to 0.84), so the
truth is probably between the two. Over £27 million of assets: 0.89 (0.80 to 0.95), on 21 failures. All sizes: 0.83 (0.79 to 0.88), 105 failures.

With the levels set on practice (High: the riskiest 10% of going companies; Medium: the next 20%), in the test:

| Level | Failed companies | Going companies |
|---|---|---|
| High | 51% | 6% |
| Medium | 32% | 17% |
| Low | 17% | 77% |

Limits: failed companies whose newest accounts were over a year old, or whose PDF couldn't be read, aren't in the test. Going companies were
picked partly for still being fine today. The real chance of failing can't be read from the score. Profit and turnover are read without
a cross-check. Finance, property and public bodies were left out.

**On the website from 23 December 2026**, after the owner saw it. Companies that file electronically are scored from those figures. On 91 practice
companies whose accounts exist both ways, the average score difference was 0.035 and 83 kept the same level. Group accounts are
always read from the PDF, because their tagged figures are often the parent company's alone. This use of electronic figures was decided after the test.

**Correction, 25 December 2026.** An independent check found that group accounts were often read from the parent company's own balance sheet, on the
website and in this study (57 of 197 readable practice groups). Group accounts have no score until the reader is fixed and the model
retrained. Audit-exempt subsidiaries never reached this model on the website because of a spelling difference. The website now quotes 0.84
(0.81 to 0.87), cross-validated over both groups together, instead of the test's 0.88. All figures above are provisional.

**Later on 25 December 2026.** The reader now accepts only a sheet headed as the group's (38 read of 60 practice groups, all 38 the group's page; before,
31 of the 50 read were). Groups are scored again on that basis only, at £7.5 million or more. Cross-validated AUC for groups read from the
group's page in this study: 0.89 (0.82 to 0.95), 26 failures. Retraining is planned in `big2/`.
