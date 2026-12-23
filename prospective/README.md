# Prospective log

Runway's accuracy figures so far come from looking back: the model was tested on past companies whose fate was already
known. This folder is the forward-looking test. Every day, a job checks a set of companies on the live website, exactly as a
visitor's portfolio check would, and writes down what the site said, before anyone knows what will happen to them. In 12
months we look up which of them entered insolvency and see how well those scores, recorded in advance, picked them out.

## Three groups

- **Frozen group** (`frozen_cohort.json`): 2,000 active private limited companies in the rated sectors, chosen once on the
  first day by a fixed rule anyone can re-run (the lowest SHA-256 of `runway-frozen|` plus the company number). It never
  changes. It is checked over its first days, then can be checked again later to see how scores move.
- **Added group** (`frozen_added.json`): 500 wholesale and retail companies, chosen once by the same rule in
  December 2026 (the date is in the file). The website started rating that sector after the first group was fixed, so it gets its own group.
- **New filings**: each day, up to 150 companies (50 until 22 December 2026) in the rated sectors whose accounts have just appeared at Companies House
  (from Runway's daily accounts archive), chosen at random.

What real visitors look up is not recorded here. That would mean storing their searches with scores, which the privacy
page does not cover.

## What each line records

Company number (no names), group, sector, company status, accounts dates, the score and band the site showed, the main
worry and cautions shown, public-record notices, the version of the model that gave that company its score, a fingerprint
(SHA-256) of that model's file and of the scoring code on the site, and the time. Files: `log/<date>.jsonl`.

## Correction, 22 December 2026

The scores logged on 21 and 22 December are what the website showed, but their `model_version` ("4+tech5") and
`model_sha256` are wrong for most non-tech companies. The website had moved to version 5 on 20 December, and to version 5.1
for construction on 21 December, after that day's log. The log files are sealed, so they are left as they were. For those
two days, the git history of the website gives the model in use: companies whose accounts could be read electronically were
scored by version 5 (construction on the 22nd: 5.1), the rest by version 4. Wholesale and retail, rated since 20 December,
wasn't logged at all until this correction. From the next log on, every line names the model that scored that company.

## Why it can be trusted later

- `chain.txt` holds a fingerprint of every log file, each line also fingerprinting the line before, so changing any old
  file or line afterwards breaks the chain. Check it with `python prospective/seal.py --verify`.
- Each log file and the chain are timestamped with OpenTimestamps (`*.ots`), which anchors them to public timestamp
  servers that Runway does not control. The git history on GitHub dates every file too.

## Files

`pick.py` chooses the day's companies, `score.py` checks them on the website, `seal.py` fingerprints the logs,
`.github/workflows/prospective-log.yml` runs all three every day. `v5/sector_map.py` works out each company's sector from
Companies House's free monthly company data.

**Change of 23 December 2026.** Some filing software marks staff numbers "divide by 100", so 2 people read as 0.02. From today's
fix, the lookup service takes the number as printed. Scores recorded before then used the wrong staff number for roughly 1 in 8
companies that file electronically; they are left as recorded.
