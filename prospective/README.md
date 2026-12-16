# Prospective log

Runway's accuracy figures so far come from looking back: the model was tested on past companies whose fate was already
known. This folder is the forward-looking test. Every day, a job checks a set of companies on the live website, exactly as a
visitor's portfolio check would, and writes down what the site said, before anyone knows what will happen to them. In 12
months we look up which of them entered insolvency and see how well those scores, recorded in advance, picked them out.

## Two groups

- **Frozen group** (`frozen_cohort.json`): 2,000 active private limited companies in the rated sectors, chosen once on the
  first day by a fixed rule anyone can re-run (the lowest SHA-256 of `runway-frozen|` plus the company number). It never
  changes. It is checked over its first days, then can be checked again later to see how scores move.
- **New filings**: each day, up to 50 companies in the rated sectors whose accounts have just appeared at Companies House
  (from Runway's daily accounts archive), chosen at random.

What real visitors look up is not recorded here. That would mean storing their searches with scores, which the privacy
page does not cover.

## What each line records

Company number (no names), group, sector, company status, accounts dates, the score and band the site showed, the main
worry and cautions shown, public-record notices, the model version, a fingerprint (SHA-256) of the model file the site was
using, and the time. Files: `log/<date>.jsonl`.

## Why it can be trusted later

- `chain.txt` holds a fingerprint of every log file, each line also fingerprinting the line before, so changing any old
  file or line afterwards breaks the chain. Check it with `python prospective/seal.py --verify`.
- Each log file and the chain are timestamped with OpenTimestamps (`*.ots`), which anchors them to public timestamp
  servers that Runway does not control. The git history on GitHub dates every file too.

## Files

`pick.py` chooses the day's companies, `score.py` checks them on the website, `seal.py` fingerprints the logs,
`.github/workflows/prospective-log.yml` runs all three every day. `v5/sector_map.py` works out each company's sector from
Companies House's free monthly company data.
