# v6: ideas to test (not part of v5, whose plan is locked)

Noted 16 December 2026. Any new input must have a dated history, so each company is scored only with what was knowable
on the day of its accounts (no hindsight).

1. **Website history** from the Internet Archive (snapshot dates per company domain): did a site exist, when was it last
   changed, did it go dead. Main candidate, especially for tech.
2. **Gazette winding-up petitions** as a model input (dated; already shown on the site, not yet used by the model).
3. **Public-sector contracts** (Contracts Finder, dated awards): mainly construction and professional services.

Reuse v5's collected data and the committed download cache (`cache.sqlite`, committed every 500 rows since v5), so v6
only fetches what is new. Plan a fresh test set or use the prospective log, since v5's test companies will have been used.
