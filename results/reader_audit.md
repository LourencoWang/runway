# How accurately Runway reads Companies House accounts

Runway's score is only as good as the figures it reads. UK accounts are filed as tagged web pages (iXBRL), produced by
dozens of accounting packages that tag the same balance sheet in different ways. This audit measures how often the
reader gets a company's balance sheet right, without anyone checking by hand.

## Method

- **3,000 real filings**: the latest readable accounts of 3,000 UK tech companies, picked at random (seed 42) from the
  companies Runway's models learned from. The documents were already downloaded, so the audit made no new requests.
- **Both readers on every filing**: the website's reader (`worker/worker.js`, used for lookups) and the model's reader
  (`v4/runway_v4.py`, used for training data).
- **The accounts check themselves.** A balance sheet must add up: fixed assets plus current assets, minus creditors and
  provisions, equals shareholders' funds. A reading that doesn't add up has misread something. The audit also checks
  that cash, debtors and stock fit inside current assets, and that the two readers agree.
- **Failures grouped by cause**: by accounting software, accounts format, and tags that appear only in failed filings.
- Script: [`v4/audit_reader.py`](../v4/audit_reader.py). Raw summaries: [`reader_audit_before.json`](reader_audit_before.json),
  [`reader_audit_after.json`](reader_audit_after.json).

## Results (8 December 2026)

| | Before | After fixes |
|---|---:|---:|
| Filings that could be read at all | 98.1% | 98.1% |
| Balance sheets that add up exactly as read | 88.6% | **99.1%** |
| Needed a forced balance (model's reader) | 5.7% | **0.6%** |
| Website reader: balance sheet doesn't add up | 334 of 2,942 | **19 of 2,942** |
| Website and model read different figures | 225 of 2,942 | **11 of 2,942** |
| Accounts filed through Companies House web filing that don't add up | 130 of 454 | **4 of 454** |

The remaining 0.9% are mostly filings where a figure is missing from the tags altogether. The website shows those as
"check the figures" instead of a score.

## The patterns found and fixed

1. **Negative totals filed without the minus sign.** Common in Companies House's own web filing: net current
   liabilities, total assets less current liabilities and equity were stored as positive numbers. One company with
   **-£119,684** of equity was read as **+£119,684**, so a company owing more than it owned looked healthy. A total is
   now flipped only when the flipped value makes the balance sheet add up and the original doesn't.
2. **No fixed-assets total.** Some packages tag only the parts (property and equipment, intangibles, investments).
   Fixed assets are now the sum of the parts when no total is tagged.
3. **Micro-entity format lines.** Prepayments, share capital called up but unpaid, and accruals can sit outside the
   usual subtotals in micro-company accounts. They are now counted.
4. **Provisions tagged as negative numbers** (for example deferred tax) are now read as liabilities.
5. **Retained earnings tagged as a part of total equity** (found by an outside reviewer on one company, then fixed for
   every filing that uses the same tagging).

Both readers use the same steps. The only difference: the model's reader may force a balance as a last resort (as its
pre-registration allows), while the website never does, so a filing that still doesn't add up is flagged, not hidden.

## Regression tests

The 72 real problem filings from the audit are kept as a reference set: [`tests/fixtures/reader_golden.json`](../tests/fixtures/reader_golden.json).
Every change to either reader must still read all 72 correctly:

```
python3 tests/test_reader_golden.py     # the model's reader
node tests/test_reader_golden.mjs       # the website's reader
```

The reader changes are logged in the v4 pre-registration ([`v4/PREREGISTRATION_v4.md`](../v4/PREREGISTRATION_v4.md),
changelog 1), committed before any v4 model was trained.

## What isn't covered

About 4 in 10 companies' latest accounts are PDFs or paper scans, mostly larger companies. These can't be read
automatically yet; the site asks the user to type the figures in. From 1 April 2028 all UK accounts must be filed in the
tagged format, so this gap will close.
