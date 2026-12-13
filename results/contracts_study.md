# Do public-sector contracts help predict insolvency? (study, 14 December 2026)

Study only: nothing on the website changed. Script: `v5/contracts_study.py`. Data: Contracts Finder awards from the Open
Contracting Partnership's free bulk files (no Companies House API requests), matched to companies by company number:
115,318 awards to 30,100 companies. The bulk files are published from 2020 onwards.

## Result: no gain, because almost none of Runway's companies win public contracts

| Comparison | Training rows | Check rows (2023) | Companies with a contract in the look-back | AUC without | AUC with |
|---|---|---|---|---|---|
| Filings 2021 to 2023, 12-month look-back (fair: full history for every row) | 5,280 | 2,712 | 0.3% to 0.4% | 0.785 | 0.785 |
| Filings 2017 to 2023, 24-month look-back (history incomplete before 2022) | 9,661 | 2,712 | | 0.794 | 0.794 |

Only about 1 in 250 companies in Runway's sectors and size range won a public contract in the year before their accounts,
so the input almost never fires. Among those that did, the failure rate was no lower (26% against 19%, a very small group).

## Decision

Leave public contracts out of v5. The matched awards file is kept on Drive (`v5/contracts_awards.parquet`) in case a
future sector, such as construction suppliers to councils, makes it worth another look.
