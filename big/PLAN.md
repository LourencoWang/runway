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
