# Plan — ECE Job Alerts

## Goal
Once a day, collect fresher-level ECE openings per person, filter them, update a per-person installable website (PWA) and email the best new jobs. Fully separate from the QA Job project.

## The three profiles
| id | Target area | Status |
|---|---|---|
| `pd` | Physical Design (VLSI): PD / P&R / STA / floorplan / CTS | template in `profiles/pd.json` |
| `networking` | Networking: network engineer / NOC / routing & switching | template in `profiles/networking.json` |
| `third` | ECE — role TBD (rename id once known) | template in `profiles/third.json` |

All: ECE, graduated May 2026, freshers (0–2 yrs). The PD friend also did a paid training at a private company (so hide "pay for training/placement" posts hard).

## Decisions made
- One repo, three profiles (one JSON each). Engine is shared; config differs.
- Separate folder + separate git repo from QA Job. Personal GitHub only (see CLAUDE.md).
- One site, one sub-page per person: `/pd/`, `/networking/`, `/third/`. Saved jobs/notes stay per person.
- One email per profile, to that person.
- Sources: company career-page feeds first (Greenhouse / Lever / Ashby / Workday / SmartRecruiters); JSearch only sparingly (free plan = 200 calls/month per key).
- No scraping of LinkedIn / Naukri (they block bots).

## Differences from QA Job
| Area | Setting |
|---|---|
| Experience | 0–2 yrs + fresher / graduate trainee / GET / "2025–2026 batch" |
| Location | per profile (Bangalore, Hyderabad, Chennai, Pune, remote) — fill in profile |
| Scam filter | stricter: training fee, registration fee, placement guarantee, "pay after job" |
| Match ★ | strong keyword match per profile (tools like Innovus/ICC2/PrimeTime for PD; CCNA/BGP/OSPF for networking) |
| Titles | broad: PD roles often appear as VLSI / STA / Physical Design Engineer / Design Engineer |

## Planned folder layout (to build)
```
config/            shared settings (scam words, shift words, sources)
companies/         per-domain company lists (semiconductor.json, networking.json, ...)
profiles/          one JSON per person (roles, keywords, locations, experience)
scripts/           fetch_jobs.py, notify.py  (loop over profiles)
docs/              website (GitHub Pages) -> docs/<id>/data/jobs.json
.github/workflows/ daily-jobs.yml
planning/          these notes
```

## Build order
1. Copy the engine from QA Job; make it profile-driven (`--profile pd` or loop all).
2. Company lists: semiconductor/EDA (PD, third?) and networking/telecom.
3. Fill the three profiles (user supplies the real data).
4. PWA with per-profile pages; scam + experience filters tuned for freshers.
5. Email digest per profile (secrets: `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_TO_PD`, `EMAIL_TO_NETWORKING`, `EMAIL_TO_THIRD`, `EMAIL_BCC`, `RAPIDAPI_KEY`).
6. Workflow schedule at a different time than QA Job (Workday rate-limits per IP). Test with `--preview` / `--test`.
7. User creates the GitHub repo `ece_job_alerts` (personal), pushes, sets secrets, enables Pages (Source: GitHub Actions).

## Open items (user to provide later)
- Third friend's target role.
- Per friend: preferred cities, WFH or not, expected skills/tools, any companies to include or avoid.
- Whether JSearch gets its own RapidAPI key.
- Which Gmail sends the emails (new one recommended).
