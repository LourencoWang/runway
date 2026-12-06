# When each rule was fixed

Git commit dates can be set by whoever makes the commit, so they prove nothing on their own. The times below are recorded by GitHub's servers when each commit was pushed. Anyone can check them on the repository's activity page (https://github.com/LourencoWang/runway/activity) or with `gh api repos/LourencoWang/runway/activity`.

| Pushed (UTC) | Commit | What it fixed in place |
|---|---|---|
| 5 Dec 2026, 17:52:38 | `c6a34a9` | v2 pre-registration (`PREREGISTRATION.md`) |
| 5 Dec 2026, 17:57:37 | `1a6c45f` | v2 notebook |
| 5 Dec 2026, around 18:45 | | First real Companies House download (v2 smoke test, after `2c752c5`) |
| 6 Dec 2026, 01:50 | | v2 results printed in Colab |
| 6 Dec 2026, 02:07:10 | `f565edc` | v2.1 pre-registration (`PREREGISTRATION_v2.1.md`) |
| 6 Dec 2026, 02:10:12 | `ee665ab` | v2.1 notebook |
| 6 Dec 2026, around 02:15 | | First v2.1 run (smoke test); full run started around 02:20 |
| 6 Dec 2026, around 20:50 | | v2.1 test results printed in Colab |

Rows without a commit are taken from the Colab session, not from GitHub, so they are the author's record rather than an independent one. Every commit between the v2.1 pre-registration and the results changed only how the download runs (speed, saving progress, error handling) or added the original 20's hand-entered balance sheets, which the v2 change log records; none changed a label, filter, feature, split or model.

The v2 data was downloaded before the v2.1 pre-registration was written. The pre-registration says so and lists exactly what had been seen: v2's results, filter counts and company counts by year, but no score on any company filed in 2024 or 2025.
