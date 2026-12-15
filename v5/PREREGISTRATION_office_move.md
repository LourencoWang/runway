# Pre-registration: does moving the registered office to an insolvency practitioner's address warn of insolvency?

Written and committed on 15 December 2026, before any of the data below has been looked at. Until this test is run and
passes, the check page does not show this signal as a warning (it was shown from 14 to 15 December 2026 and was taken down
because it was untested). Changes to this plan after the data is looked at will be dated amendments, and the original
stays in the git history.

## Question

When a company in a rated sector moves its registered office to an address that insolvency practitioners use, how often
does a formal insolvency follow, how soon, and how does that compare with companies that move their office anywhere else?

## The address list (frozen)

- **Source.** Liquidation, administration and receivership notices in The Gazette (notice codes 2410, 2421 and 2441)
  published from 1 January 2025 to 30 November 2026, as stored in the `gazette-warnings-data` release by
  `v5/gazette_warnings.py`.
- **What counts as an address.** In each notice, every UK postcode together with the address line immediately before it.
  The match key is the postcode (spaces removed) plus the first building token of that line: the leading building number,
  or else the first word of the building name, lower-cased with punctuation removed.
- **Which addresses count.** A key named in notices for at least 5 different companies.
- **Frozen.** The list is built once from the data above and committed as `results/office_move_addresses.json` (keys and
  counts only) before the cohort below is matched to it. It is not rebuilt during the study.

## The cohort

- Companies in the v5 collection (`v5/collect.py`, every status, never-seen companies) in the four rated sectors: tech,
  information and communication, professional services and construction.
- Every registered office change (filing type AD01) dated 1 January 2021 to 28 February 2025, with the new address taken
  from the filing's description values. Where the cache lacks the new address, it is fetched once from the filing history.
- One row per change. A company that moves twice contributes two rows; intervals are bootstrapped by company.

## Outcome

A formal insolvency within 3, 6 and 9 months after the AD01 date: a winding-up order, creditors' voluntary liquidation,
administration or receivership, from Companies House insolvency cases or Gazette notices (codes 2410, 2421, 2441, 2452),
whichever is earlier. The data must run to at least 30 November 2025, so every row has 9 months of follow-up.

## Comparison

Moves to a listed address against moves to any other address, in the same cohort. Reported: counts, the share followed by
insolvency at 3, 6 and 9 months in each group, the relative risk with a 95% bootstrap interval (2,000 resamples by company),
and, for listed moves followed by insolvency, the median and quartiles of days from the move to the insolvency.

## Hand check

50 matched moves, drawn at random with a fixed seed (20261215) before outcomes are looked at, are checked by hand against
the filing and the Gazette notices: is the new address really an insolvency practitioner's office, or a shared building or
an accountancy firm that also does ordinary registered office work? The share confirmed is reported.

## The bar for warning status

All of these must hold:

1. Relative risk at 9 months of at least 3, with the lower end of its 95% interval at least 2.
2. At least 20 listed moves followed by insolvency within 9 months.
3. Median time from the move to the insolvency of at least 30 days. A move that mostly happens at or after the appointment
   adds nothing beyond the company's status.
4. At least 80% of the 50 hand-checked matches confirmed as insolvency practitioners' offices.

If it passes, the warning returns with its evidence line (for example "N% of companies that did this became insolvent
within 9 months"). If it fails, the move is shown only as a dated fact in the filing record, and the result is published
either way in `results/office_move_study.md`.
