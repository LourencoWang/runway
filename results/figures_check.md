# Are Runway's figures right? A hand check against filed accounts

Checked on 15 December 2026. The audit asked for the figures Runway reads to be compared by hand with the filed
documents, and for the error rate to be published. This is that check.

## How the sample was drawn

- Random company numbers between 08000000 and 15999999 (seed 20261215) were looked up on runwaycheck.co.uk, one at a
  time, until 22 active companies in the four rated sectors had accounts Runway could read.
- 242 numbers were tried. 89 were active companies, 31 of them in the rated sectors. 9 of those 31 had no accounts
  Runway could read: two filed dormant accounts, and the others had no accounts yet or accounts the lookup could not
  read (several had recent accounts on file, probably filed as PDF only). So about 3 in 10 live companies in the
  rated sectors get no automatic figures today.
- For each of the 22, the balance sheet in the filed accounts (the PDF on Companies House) was read by eye and typed in.
  The values are in `tests/fixtures/figures/hand_checked.json`, with the lookup's answer for each company beside it.

## What was found

145 figures were compared across the 22 companies.

| Result | Figures | Share |
| --- | --- | --- |
| Same as the filed accounts | 140 | 96.6% |
| Wrong value | 2 | 1.4% |
| In the accounts but shown as n/a | 3 | 2.1% |

20 of the 22 companies had every figure that Runway uses right.

The two wrong values:

1. **Traderpharm Ltd (12183972).** Long-term creditors shown as 131,200; the accounts say 130,000. The 1,200 of
   accruals was added to that line. Total liabilities and net assets are right, so the ratios are not affected.
2. **Georgemoney Limited (14940815).** Profit and loss reserve read as +258; the accounts show (258), a loss. The
   filing tags the loss without its minus sign. The reserve is used by the score (accumulated profit / assets), so
   this company's score is slightly too kind. Net assets are right.

The three n/a figures are debtors (two companies) and the profit and loss reserve (one company). Debtors are shown
for information only. The reserve is used by the score when present.

Other things noticed, none of them wrong numbers:

- "Accruals and deferred income" shown as its own line in the accounts appears under Provisions on Runway (6 of 22
  companies). The amount is right and is counted as a liability either way; only the label differs.
- Current assets on Runway include "prepayments and accrued income" when the accounts show them as a separate line
  (4 companies). That is the usual way to count them.
- Figures in pounds and pence (1 company) are read correctly and shown rounded to the pound.
- Two companies had every line at zero, and the page already declines to rate them.
- One company filed dormant accounts (no business in the year) but was rated Low risk. From 15 December 2026 the
  lookup passes on the dormant label and the page shows "Not rated" for dormant accounts.

## What changes

- Dormant accounts: shown, never scored (done, 15 December 2026).
- The reserve sign and the accruals line should be fixed in the reader that builds the training data and in the
  lookup together, before v5 is trained, so the model learns from the same numbers it is shown. Fixing only the
  lookup would make live figures differ from the ones the model was trained on.
- `tests/test_figures_render.py` opens all 22 companies on the check page and fails if any shown figure stops
  matching the filed accounts, or if one of the known differences above changes without this file being updated.

The sample is small. With 2 wrong values in 145, the true error rate for a figure could plausibly be anywhere from
about 0.4% to 5% (95% interval). A larger check would narrow it.
