# ECE Job Alerts

Every morning (scheduled for 6:17 AM IST, though GitHub can start it late) this repo:

1. Collects openings from company career pages, plus LinkedIn / Naukri / Indeed postings through JSearch.
2. Keeps **fresher jobs (0–2 years)** in **Bangalore and Hyderabad** first, then Chennai and Pune.
3. Sorts them for two roles: **Physical Design** and **5G / Wireless**. **Exact role** jobs come first. **Related ECE** jobs (GET, embedded, verification, test) come after.
4. Hides anything that asks for money: fees, deposits, pay-after-placement and placement courses.
5. Updates the website (an installable phone app) and sends one Telegram message with a section per role.

## Labels

| Label | Meaning |
|---|---|
| Exact role | The job itself is Physical Design or 5G / wireless work |
| Related ECE | Another job that ECE freshers can apply for |
| ★ Good match | Exact role, asks for 1 year or less, uses several of the resume skills |
| ✓ Company site | Straight from the company's own career page |
| ✓ Trusted | A company on our trusted list, found through a job board |
| ⚠ Verify first | Not on the trusted list: check the company before applying |
| 📝 Bond | You must agree to stay for a fixed time: ask the details before signing |
| 🎓 Training + job | The post mentions free or paid training with the job |

## Files

| Path | Purpose |
|---|---|
| `profiles/*.json` | One file per role: titles, skills, cities, JSearch queries |
| `companies/*.json` | Trusted companies and their career feeds |
| `config/search.json` | Shared rules: experience, money filter, cities, JSearch calls per day |
| `scripts/fetch_jobs.py` | Fetch, filter and save to `web/public/data/jobs.json` |
| `scripts/notify.py` | Telegram message and optional emails |
| `web/` | The website (React + Vite), built and published to GitHub Pages |
| `tests/` | Quick checks for the matching rules |
| `.github/workflows/daily-jobs.yml` | Schedule: search → website → Telegram |

## Setup on GitHub

1. **Settings → Secrets and variables → Actions → New repository secret**: `RAPIDAPI_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
2. **Settings → Pages → Source:** GitHub Actions.
3. **Actions → Daily ECE job alerts → Run workflow.** Tick *Send the Telegram message* only if the group should get it.

The site is at `https://<github-username>.github.io/<repo-name>/`.

Email is optional. To turn it on, add `SMTP_USER`, `SMTP_PASSWORD` (a Gmail App Password), `EMAIL_TO_PD`, `EMAIL_TO_WIRELESS` (comma-separated for several people) and `EMAIL_BCC` (the only address that gets failure alerts).

**Install on a phone:** open the site, then *Install app* (Android) or *Share → Add to Home Screen* (iPhone). Saved jobs and notes stay on that phone; use **Back up list** now and then.

## Run locally

Copy `.env.example` to `.env` and fill it in.

```bash
pip install -r requirements.txt
python scripts/fetch_jobs.py --jsearch-limit 0   # company pages only (a normal run uses 4 JSearch calls)
python scripts/notify.py --preview               # show the messages, send nothing
python -m unittest discover tests                # check the matching rules

cd web && npm install && npm run dev             # view the site at http://localhost:5173
```

After changing the site, bump the version in `web/public/sw.js`. GitHub builds the site itself, so never commit `web/dist`.

## Common changes

| Want to | Change |
|---|---|
| Use more or fewer JSearch calls | `queries_per_role_per_day` in `config/search.json` (2 = 4 calls a day, about 120 a month; the free plan has 200) |
| Use a new RapidAPI key | Only the `RAPIDAPI_KEY` secret (and `.env`) |
| Add a trusted company | Add its name to a file in `companies/`, with its feed if it has one |
| Skip a broken company page | `"enabled": false` on its line |
| Add a role | Add a file in `profiles/` |

`JSearch … HTTP 429` means the monthly free calls are used up; company pages still work. Workday sites block frequent requests, so only 5 of those companies are checked per day, in rotation.
