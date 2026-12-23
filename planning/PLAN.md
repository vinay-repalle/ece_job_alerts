# Plan — ECE Job Alerts

## Goal
Once a day, collect fresher-level ECE openings per person, filter them, update a per-person installable website (PWA) and email the best new jobs. Fully separate from the QA Job project.

## Status
Built on 2026-12-23. How it works and how to set it up: [README.md](../README.md). The rest of this file is the history of decisions.

The website moved from plain JavaScript (`docs/`) to React + Vite (`web/`) the same day, at the user's request.

## The profiles
| id | Target area | People |
|---|---|---|
| `pd` | Physical Design (VLSI): PD / P&R / STA / floorplan / CTS | 1 |
| `wireless` | 5G / wireless: PHY, protocol stack, embedded | 2 |

All: ECE, graduated May 2026, freshers (0–2 yrs). The PD friend also did a paid training at a private company (so hide "pay for training/placement" posts hard).

## Decisions made
- One repo, three profiles (one JSON each). Engine is shared; config differs.
- Separate folder + separate git repo from QA Job. Personal GitHub only (see CLAUDE.md).
- One site, one sub-page per person: `/pd/`, `/networking/`, `/third/`. Saved jobs/notes stay per person.
- One email per profile, to that person.
- Sources: company career-page feeds first (Greenhouse / Lever / Ashby / Workday / SmartRecruiters); JSearch only sparingly (free plan = 200 calls/month per key).
- No scraping of LinkedIn / Naukri (they block bots).

## Decisions from 2026-12-23 (override anything above or below that conflicts)
- Build two role profiles now (`pd`, `wireless`).
- `pd`: Physical Design / STA / entry ASIC backend. Resume (trained on ICC2, Design Compiler, StarRC, PrimeTime; 14 nm and 28 nm).
- `networking` is wrong as templated: the resume is 5G / wireless (5G NR PHY, OpenAirInterface, NTN, C/C++, Python, Linux). Rename it to `wireless`; secret becomes `EMAIL_TO_WIRELESS`. Companies such as Qualcomm, Nokia, Ericsson, Samsung R&D, MediaTek, Tejas, Radisys.
- All are freshers. Main role ranks first; other ECE fresher roles (GET, embedded, verification, test) stay but rank lower.
- Cities: Bangalore and Hyderabad first, then others (Chennai, Pune).
- Companies: any trusted one (MNC, large firm, startup). Not on the trusted list and no warning signs: show lower, marked "verify first".
- Free training with a confirmed job: show, marked "training + job". Any fee, deposit or pay-after-placement: hide. "Placement assistance/guarantee" courses: hide.
- Sources: official career pages first, JSearch for LinkedIn / Naukri postings (partial). No scraping.
- No AI API key is needed (QA Job uses none).
- JSearch: starts on QA Job's RapidAPI key; the user will swap in a new key later (only `RAPIDAPI_KEY` changes, no code change). No 1-call cap: use 2 queries per role per day (4/day, about 120/month), with the number set in config. Until the swap, both projects share 200 calls/month (QA Job uses about 155), so on HTTP 429 carry on with company pages only. Use `--jsearch-limit 0` while developing.
- Email is optional: the SMTP values are still empty in `.env`. Skip email cleanly when they are blank; Telegram is the main channel. If used, it can reuse QA Job's Gmail sender (user copies the values by hand).
- Telegram bot and group tested on 2026-12-23: a test message was delivered.
- Telegram alerts as well as email: ONE shared group for all friends, each message split into sections (Physical Design, 5G / wireless). Secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
- One website for everyone with a filter by role (replaces separate per-person pages).
- The third friend targets the same role as the 5G / wireless one, and that resume has arrived (PDSCH/PDCCH in MATLAB 5G Toolbox, L1/L2/L3 knowledge, MAC/RLC/PDCP/RRC, C, embedded). Both share the `wireless` profile: merge the skills of the two resumes and remove `profiles/third.json`. `EMAIL_TO_WIRELESS` holds both addresses, comma-separated.
- Resume PDFs are git-ignored. Never copy names or contact details into tracked files.
- Commit messages: no `Co-Authored-By` or Claude mention.

## Differences from QA Job
| Area | Setting |
|---|---|
| Experience | 0–2 yrs + fresher / graduate trainee / GET / "2025–2026 batch" |
| Location | per profile (Bangalore, Hyderabad, Chennai, Pune, remote) — fill in profile |
| Scam filter | stricter: training fee, registration fee, placement guarantee, "pay after job" |
| Match ★ | strong keyword match per profile (tools like Innovus/ICC2/PrimeTime for PD; CCNA/BGP/OSPF for networking) |
| Titles | broad: PD roles often appear as VLSI / STA / Physical Design Engineer / Design Engineer |

## Possible later additions
- A separate RapidAPI key for JSearch (only the `RAPIDAPI_KEY` secret changes).
- Email, by filling in the SMTP values.
- More cities (Noida has many chip jobs): add them in `config/search.json` and in each profile's `locations`.
