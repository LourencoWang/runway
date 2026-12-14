# How early do Gazette insolvency notices warn? (study, 14 December 2026)

Script: `v5/gazette_lead_time.py`. Data: every corporate insolvency notice in The Gazette from January 2025 to November
2026 (76,033 notices, 66,257 companies), the same files behind the check page's "On the public record" panel (release
`gazette-warnings-data`, rebuilt daily by `v5/gazette_warnings.py`). Free data, no Companies House requests. Companies are
matched across notices on their exact normalised name, because only about half of notices print a company number.

## Results

**When a winding-up petition is advertised, insolvency usually follows within weeks.** Of 7,880 companies with a petition
advertised at least nine months before the end of the data:

| What happened next | Share |
|---|---|
| Insolvency notice within 9 months (winding-up order, creditors' voluntary liquidation or administration) | 61.8% |
| Petition dismissed in The Gazette, and no insolvency notice | 3.0% |
| Neither on the record (usually paid off or withdrawn, which isn't always advertised) | 35.2% |

Among those that became insolvent, the median gap from the petition notice to the insolvency notice was 21 days
(quartiles 19 and 49 days). Most became winding-up orders (3,582), then creditors' voluntary liquidations (1,143) and
administrations (148).

**But most insolvencies have no petition first.** Of 21,540 insolvencies at least a year into the data:

| Insolvency | Companies | Petition in the year before | Median warning |
|---|---|---|---|
| Creditors' voluntary liquidation | 16,319 | 6.3% | 33 days |
| Winding-up order | 3,423 | 82.5% | 25 days |
| Administration | 1,796 | 6.0% | 25 days |
| All | 21,540 | 18.4% | 26 days |

Creditors' voluntary liquidations and administrations are started by the company itself, so there is rarely a petition.

## What this means

- **For the website:** a petition on the record is a strong, specific warning (about 6 in 10 end in insolvency within nine
  months), so the check page now shows it, with the notice, above the score. It catches roughly 1 in 5 insolvencies, a few
  weeks early. The panel also shows strike-offs under way and a registered office recently moved to an address that
  insolvency practitioners use (702 such postcodes appear in five or more liquidation, administration or receivership
  notices in two years). That last signal has not been measured yet: it needs Companies House office histories, which the
  v5 collection has, so it can be checked after the v5 collection finishes.
- **For the model:** Runway predicts insolvency in the 12 months after accounts are filed, from what was known on the
  filing day. A petition comes a median of 26 days before insolvency, so on the filing day there is almost never one yet.
  Using petitions published after that day would leak the outcome into the inputs. So these notices stay out of v5, and
  they are unlikely to help a filing-day model. They would matter for a different design, "risk from today, using
  everything public today", which would need its own written plan before any data is looked at.
