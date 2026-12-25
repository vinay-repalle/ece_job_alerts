"""Daily job fetch: collect → filter → de-duplicate → merge with history → web/public/data/jobs.json

Usage (local):
    python scripts/fetch_jobs.py                     # full run (uses 4 JSearch calls)
    python scripts/fetch_jobs.py --jsearch-limit 0   # company pages only, saves JSearch quota
    python scripts/fetch_jobs.py --only lever,greenhouse -v --dry-run
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from common import (CONFIG_FILE, JOBS_FILE, COMPANIES_DIR, load_companies, load_env, load_json, load_profiles,
                    make_session, now_utc, read_config, save_json, today_ist)
from filters import Rules
from sources import (COMPANY_SITE, RawJob, WorkdayClient, fetch_ashby, fetch_eightfold, fetch_greenhouse, fetch_jsearch,
                     fetch_lever, fetch_oracle, fetch_smartrecruiters, fetch_talentbrew, fetch_workday, fetch_zoho)

TRUST_RANK = {"company": 0, "trusted": 1, "verify": 2}
WORKERS = 8                # different companies at the same time; each company still gets one call at a time


def log(msg: str) -> None:
    print(msg, flush=True)


def jsearch_window(search: dict, max_age: int) -> str:
    """Normal daily run → config value; a longer look-back (e.g. first run) → wider window."""
    if max_age == search["max_age_days"]:
        return search["jsearch"]["date_posted"]
    return "today" if max_age <= 1 else "3days" if max_age <= 3 else "week" if max_age <= 7 else "month"


def todays_queries(profiles: list[dict], per_role: int, day: int) -> list[str]:
    """`per_role` queries for each role, taking turns day by day when a profile lists more."""
    out = []
    for i in range(per_role):                     # interleaved, so --jsearch-limit 2 still covers both roles
        for p in profiles:
            qs = p["jsearch_queries"]
            if i < len(qs):
                out.append(qs[(day * per_role + i) % len(qs)])
    return list(dict.fromkeys(out))


def fetch_company(co: dict, oldest) -> list[RawJob]:
    session = make_session()
    ats = co["ats"]
    if ats == "eightfold":
        return fetch_eightfold(co, session, oldest)
    if ats == "oracle":
        return fetch_oracle(co, session, oldest)
    simple = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby, "talentbrew": fetch_talentbrew,
              "smartrecruiters": fetch_smartrecruiters, "zoho": fetch_zoho}
    if ats not in simple:
        raise ValueError(f"unknown ats '{ats}'")
    return simple[ats](co, session)


def collect(companies: list[dict], search: dict, profiles: list[dict], only: set, jsearch_limit: int | None, now,
            max_age: int):
    raw, errors, skipped, per_source = [], [], [], {}
    wd_cfg = read_config(COMPANIES_DIR / "_workday.json")
    enabled = [co for co in companies if co.get("ats") and co.get("enabled", True) and (not only or co["ats"] in only)]
    others = [co for co in enabled if co["ats"] != "workday"]
    workday = [co for co in enabled if co["ats"] == "workday"]
    oldest = now - timedelta(days=max_age, hours=12)

    def keep(co, got):
        for job in got:
            job.company_lists = co["lists"]
        raw.extend(got)
        per_source[co["name"]] = len(got)
        log(f"  ✓ {co['name']:<24} {len(got):>4} postings")

    def safe(co):
        try:
            return fetch_company(co, oldest), None
        except Exception as e:                      # one broken site must not stop the run
            return [], str(e) or e.__class__.__name__

    with ThreadPoolExecutor(WORKERS) as pool:
        for co, (got, err) in zip(others, pool.map(safe, others)):
            if err:
                errors.append(f"{co['name']}: {err}")
                log(f"  ✗ {co['name']:<24} {err}")
            else:
                keep(co, got)

    # Workday sites block busy callers for hours, so only a few are checked per day, in rotation.
    per_day = wd_cfg["companies_per_day"]
    if workday:
        start = (now.toordinal() * per_day) % len(workday)
        workday = (workday[start:] + workday[:start])[:per_day]
        log(f"  Workday companies today: {', '.join(co['name'] for co in workday)}")
    client = WorkdayClient(make_session(), pause=wd_cfg["pause_seconds"], budget_seconds=wd_cfg["budget_seconds"],
                           cooldown=wd_cfg["cooldown_seconds"], max_details=wd_cfg["max_detail_pages"])
    busy_streak = 0
    for co in workday:
        if client.out_of_time() or busy_streak >= 2:
            skipped.append(co["name"])
            log(f"  – {co['name']:<24} skipped (Workday is busy; tried again in a few days)")
            continue
        try:
            keep(co, fetch_workday(co, wd_cfg["pages"], client, now, max(max_age, wd_cfg["max_age_days"])))
            busy_streak = 0
        except Exception as e:
            if "busy" in str(e) or "budget" in str(e):
                skipped.append(co["name"])          # normal for Workday; retried on its next turn
                busy_streak += 1
                log(f"  – {co['name']:<24} busy, skipped today")
            else:
                errors.append(f"{co['name']}: {e}")
                log(f"  ✗ {co['name']:<24} {e}")

    remaining = None
    if not only or "jsearch" in only:
        key = os.environ.get("RAPIDAPI_KEY")
        queries = todays_queries(profiles, search["jsearch"]["queries_per_role_per_day"], now.toordinal())
        if jsearch_limit is not None:
            queries = queries[:jsearch_limit]
        if queries and not key:
            errors.append("JSearch: RAPIDAPI_KEY not set")
        elif queries:
            got, remaining, errs = fetch_jsearch(queries, jsearch_window(search, max_age), key, make_session())
            errors.extend(errs)
            per_source["JSearch"] = len(got)
            raw.extend(got)
            log(f"  ✓ {'JSearch (Google Jobs)':<24} {len(got):>4} postings   (calls left this month: {remaining})")
            for e in errs:
                log(f"  ✗ {e}")
    return raw, errors, skipped, per_source, remaining


def load_details(jobs: list[RawJob]) -> None:
    """Full descriptions for the promising jobs only."""
    fast = [j for j in jobs if j.detail and not j.detail_slow]
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(lambda j: j.load_detail(), fast))
    for job in jobs:
        job.load_detail()                           # Workday: one by one, paced


def filter_jobs(raw: list[RawJob], rules: Rules, max_age: int, now, verbose: bool):
    kept, dropped = [], Counter()

    def too_old(job) -> bool:
        if not job.posted_at:
            return False
        days = max(max_age, job.max_age_days or 0)
        return job.posted_at < now - timedelta(days=days, hours=12)   # 12h grace for day rounding

    def drop(reason, job):
        dropped[reason] += 1
        if verbose and reason != "title":
            log(f"    - [{reason}] {job.title} | {job.company} | {job.location}")

    candidates = []
    for job in raw:
        job.title = re.sub(r"\s+", " ", job.title or "").strip()
        roles = rules.roles(job)
        if not roles:
            drop("title", job)
        elif too_old(job):
            drop("old", job)
        elif not rules.location_maybe(job):
            drop("location", job)
        else:
            candidates.append((job, roles))
    load_details([job for job, _ in candidates])

    for job, roles in candidates:
        if too_old(job):
            drop("old", job)
            continue
        mode = rules.work_mode(job)
        locations = {p["id"]: loc for p in rules.profiles
                     if p["id"] in roles and (loc := rules.location_for(job, p, mode))}
        if not locations:
            drop("location", job)
            continue
        if rules.asks_money(job, official=job.source == COMPANY_SITE):
            drop("asks_money", job)
            continue
        if not rules.is_ece(job, roles):
            drop("not_ece", job)
            continue
        exp = rules.experience(job.title, job.description)
        if exp["min"] is not None and exp["min"] > rules.max_min_years:
            drop("experience", job)
            continue
        if rules.wrong_batch(job.title, job.description):
            drop("batch", job)
            continue
        rec = rules.to_record(job, roles, locations, exp, mode, now)
        kept.append(rec)
        if verbose:
            tiers = ", ".join(f"{k}:{v['tier']}{'★' if v['match'] else ''} {v['score']}" for k, v in rec["roles"].items())
            log(f"    + {rec['title']} | {rec['company']} | {rec['location']} · {exp['text'] or 'exp n/a'} | {rec['trust']} | {tiers}")
    return kept, dropped


def dedupe(records: list[dict]) -> dict[str, dict]:
    """The same job from two places becomes one card with all its links; the company's own page wins."""
    by_id: dict[str, dict] = {}
    official_by_key: dict[str, dict] = {}
    for rec in sorted(records, key=lambda r: TRUST_RANK[r["trust"]]):       # company pages first
        prev = by_id.get(rec["id"])
        if prev is None and rec["trust"] != "company":
            prev = official_by_key.get(rec["key"])
        if prev is None:
            by_id[rec["id"]] = rec
            if rec["trust"] == "company":
                official_by_key.setdefault(rec["key"], rec)
            continue
        urls = {l["url"] for l in prev["links"]}
        prev["links"] = (prev["links"] + [l for l in rec["links"] if l["url"] not in urls])[:5]
        prev["location"] = " / ".join(dict.fromkeys(prev["location"].split(" / ") + rec["location"].split(" / ")))
    return by_id


def merge_history(history: dict[str, dict], found: dict[str, dict], today: str) -> None:
    """Adds today's jobs to `history`. A job seen on a board first and on the company page later (or the
    other way round) stays one card."""
    official_keys = {j["key"] for j in history.values() if j["trust"] == "company"}
    for jid, rec in found.items():
        if rec["trust"] != "company" and rec["key"] in official_keys:
            continue                                # already listed from the company's own page
        old = history.get(jid)
        if old is None and rec["trust"] == "company":
            old = history.pop(rec["key"], None)     # was listed from a job board until now
        rec["first_seen"] = old["first_seen"] if old else today
        rec["last_seen"] = today
        history[jid] = rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-age-days", type=int, help="override max_age_days from config/search.json")
    ap.add_argument("--only", help="comma list of sources, e.g. eightfold,oracle,talentbrew,workday,greenhouse,lever,ashby,"
                                   "smartrecruiters,zoho,jsearch")
    ap.add_argument("--jsearch-limit", type=int, help="use only the first N JSearch queries (0 = skip; saves quota)")
    ap.add_argument("--dry-run", action="store_true", help="do not write web/public/data/jobs.json")
    ap.add_argument("-v", "--verbose", action="store_true", help="show every kept / dropped job")
    args = ap.parse_args()

    load_env()
    search = read_config(CONFIG_FILE)
    profiles = load_profiles()
    companies = load_companies(profiles)
    rules = Rules(search, profiles, companies)
    only = {s.strip() for s in args.only.split(",")} if args.only else set()
    max_age = args.max_age_days or int(os.environ.get("MAX_AGE_DAYS") or 0) or search["max_age_days"]
    now = now_utc()

    log(f"Fetching jobs (posted in the last {max_age} days)…")
    raw, errors, skipped, per_source, remaining = collect(companies, search, profiles, only, args.jsearch_limit, now, max_age)
    if not raw:
        log("Every source failed — keeping yesterday's data.")
        return 1

    log(f"\nFiltering {len(raw)} postings…")
    kept, dropped = filter_jobs(raw, rules, max_age, now, args.verbose)
    found = dedupe(kept)

    previous = load_json(JOBS_FILE, {})
    history = {j["id"]: j for j in previous.get("jobs", []) if rules.recheck(j)}
    today = today_ist()
    merge_history(history, found, today)
    new_ids = [j["id"] for j in history.values() if j["first_seen"] == today]   # a second run today keeps the first one's jobs

    keep_from = (date.fromisoformat(today) - timedelta(days=search.get("retention_days", 30))).isoformat()
    jobs = [j for j in history.values() if j["first_seen"] >= keep_from]
    jobs.sort(key=lambda j: (j["first_seen"], j["score"]), reverse=True)

    out = {
        "updated_at": now.isoformat(timespec="seconds"),
        "run": {
            "date": today,
            "new_ids": new_ids,
            "matched": len(found),
            "scanned": len(raw),
            "dropped": dict(dropped),
            "errors": errors,
            "skipped": skipped,
            "sources": per_source,
            "jsearch_calls_left": remaining,
            "max_age_days": max_age,
        },
        "roles": [{"id": p["id"], "label": p["label"], "emoji": p.get("emoji", ""), "skills": p["skills"]} for p in profiles],
        "jobs": jobs,
    }

    log(f"\nMatched {len(found)} jobs ({len(new_ids)} new today) · {len(jobs)} kept in the app")
    log("Dropped: " + ", ".join(f"{k} {v}" for k, v in dropped.most_common()))
    if errors:
        log(f"Sources with problems: {len(errors)}")
    if args.dry_run:
        log("(dry run — jobs.json not written)")
    else:
        save_json(JOBS_FILE, out)
        log("Saved → web/public/data/jobs.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
