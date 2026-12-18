# v6: ideas to test (not part of v5, whose plan is locked)

Noted 16 December 2026. Any new input must have a dated history, so each company is scored only with what was knowable
on the day of its accounts (no hindsight).

1. **Website history** from the Internet Archive (snapshot dates per company domain): did a site exist, when was it last
   changed, did it go dead. Main candidate, especially for tech.
2. **Gazette winding-up petitions** as a model input (dated; already shown on the site, not yet used by the model).
3. **Public-sector contracts** (Contracts Finder, dated awards): mainly construction and professional services.

Reuse v5's collected data and the committed download cache (`cache.sqlite`, committed every 500 rows since v5), so v6
only fetches what is new. Plan a fresh test set or use the prospective log, since v5's test companies will have been used.

## Fix the model itself for missing accounts details (found 17 Dec 2026)

v5 for tech learned only from companies whose accounts Companies House holds in electronic form, so every one of
its new inputs was always filled in. When they are blank it reads that as a warning sign: blanking them on 120
test companies raised the average score by 0.12 and pushed 5 into High (`node v5/missing_facts_check.js`).
On the site this is handled by using v5 only when the accounts were read electronically, and v4 otherwise.

Model-side fix to test: during training, blank the new inputs at random for some companies (say 1 in 5), so the
model learns to give a sensible score without them. This changes the method, so it must be written into the
pre-registration as an amendment before the final run (or saved for v6), and checked on the fresh test set:
the AUC with all details must not drop, and the scores with details blanked should stay close to the full ones.

Follow-up checks (18 Dec 2026):
- Partial details are fine. Details that are often missing in training (anything needing last year's accounts, profit,
  tax, loans to directors) were blanks the model learned from, so a company with no prior year scores normally.
  The risk is only the details that were never blank in training (going-concern wording, filing delay, number of past
  accounts, late-filing notices, petitions); the site now provides all of these whenever the accounts are read.
- How often accounts can't be read: of 341 successful lookups logged before v5 went live, 175 had their accounts read
  automatically and 166 did not (Supabase counts only; this includes companies outside the rated sectors, dormant
  companies and accounts filed on paper or as a PDF). So roughly half of lookups would fall back to v4. The log doesn't
  record sector, so the share for tech alone isn't known yet. Next step: log the sector and whether v5 scored it
  (two extra columns in `lookups`, set by the worker) so this can be measured.
- The PDF reader idea (read balance sheets from PDF accounts) would also cut the fallback, for v4 and v5 alike.
