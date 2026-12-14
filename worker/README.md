# Runway company lookup (Cloudflare Worker)

Fills the Runway form from Companies House when a visitor types a company number. The Worker holds the API key, so it never reaches the browser.

- **Filing record** (dates, days late, director departures, charges, share allotments, late confirmation statements, office and auditor changes, strike-off warnings) comes from the company profile and filing history.
- **Balance sheet** is read from the latest accounts when they were filed as tagged iXBRL, using the same rules as the v2.1 notebook. Paper accounts can't be read, so the form's manual fields stay the fallback.

Each lookup costs about 4 to 8 Companies House requests and is cached for a day.

## Deploy (free plan, about 10 minutes)

1. Cloudflare dashboard > **Workers & Pages** > **Create** > **Create Worker**. Name it `runway-lookup` and click **Deploy**.
2. Click **Edit code**, replace everything with the contents of `worker.js`, and click **Deploy**.
3. **Settings** > **Variables and Secrets** > **Add**: type **Secret**, name `CH_API_KEY`, value your Companies House API key (pasted once). Save.
4. Copy the Worker's address (it ends in `workers.dev`) and set it as `LOOKUP_URL` near the top of the script in `index.html`. The lookup box appears once that's set. The live site uses the custom domain `https://api.runwaycheck.co.uk` (Worker Settings, Domains & Routes, Custom domain).
5. Recommended: put the Worker on a subdomain of a domain you already have on Cloudflare (Settings > Domains & Routes, e.g. `runway-api.viewprep.net`) and add a rate-limiting rule for it (Security > WAF > Rate limiting rules; the free plan includes one). The Worker only answers pages on `lourencowang.github.io`, but a script can fake that header, so the rate limit protects the API key's quota.

Or from a terminal: `npx wrangler deploy` in this folder, then `npx wrangler secret put CH_API_KEY`.

## Test

The reader was checked against the notebook's Python reader on four sample documents (no differences) and the origin lock, caching and filing counts were checked against a fake Companies House.


## History and batch (December 2026)

`/lookup` now also returns `history`: up to two earlier sets of accounts, each with its filing record counted as of its own filing date, so the site can show whether the score is rising or falling. This costs up to 4 extra Companies House requests per new lookup. The batch check on the site calls `/lookup?company=...&history=0` to skip it. Cached answers are stored under a new key, so old cached answers without history are ignored.

## Public-record warnings (14 December 2026)

`company.office` (registered office postcode, whether it is "care of" someone, and the date of the last AD01 move) and
`company.strikeOff` (latest GAZ1 or GAZ1(A) date, whether voluntary, and the date it was stopped, if it was) feed the check
page's "On the public record" panel. They are not model inputs. Cached answers moved to a new key (`v6`).
