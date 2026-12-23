"""Job sources: public career-page feeds, plus JSearch (Google Jobs). Each fetcher returns a list of RawJob.

Sources that need a second call for the full description set `detail`;
the pipeline only calls it for jobs that already pass the cheap checks (title, city, age).
"""
from __future__ import annotations

import html
import json
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Callable

import requests

from common import html_to_text, parse_iso

COMPANY_SITE = "Company site"


@dataclass
class RawJob:
    title: str
    company: str
    location: str
    url: str
    source: str                      # "Company site" or the job board's name
    posted_at: datetime | None
    description: str = ""
    is_remote: bool | None = None
    mode_hint: str = ""              # explicit work-mode field from the source, if any
    country: str = ""
    salary: str = ""
    apply_options: list = field(default_factory=list)   # [{"name", "url", "direct"}]
    company_lists: list = field(default_factory=list)   # which companies/*.json lists it came from
    detail: Callable[[], None] | None = None
    detail_done: bool = False
    detail_slow: bool = False        # Workday: one at a time, never in parallel
    max_age_days: int | None = None  # per-source override (Workday companies are checked every few days)

    def load_detail(self) -> None:
        if self.detail and not self.detail_done:
            self.detail_done = True
            self.detail()


class SourceError(Exception):
    pass


def get_json(session: requests.Session, url: str, **kw):
    """GET with one retry, for the feeds that don't rate-limit."""
    last = "failed"
    for attempt in range(2):
        try:
            r = session.get(url, timeout=30, **kw)
        except requests.RequestException as e:
            last = e.__class__.__name__
            continue
        if r.status_code == 429 or r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            if attempt == 0:
                time.sleep(5)
            continue
        if not r.ok:
            raise SourceError(f"HTTP {r.status_code}")
        try:
            return r.json()
        except ValueError:
            last = "non-JSON reply"
    raise SourceError(last)


# --------------------------------------------------------------------------- Workday

_POSTED_ON = re.compile(r"posted\s+(today|yesterday|(\d+)(\+)?\s+days?\s+ago)", re.I)


def workday_posted(text: str, now: datetime) -> datetime | None:
    m = _POSTED_ON.search(text or "")
    if not m:
        return None
    word = m.group(1).lower()
    if word == "today":
        days = 0
    elif word == "yesterday":
        days = 1
    else:
        days = int(m.group(2)) + (1 if m.group(3) else 0)
    return now - timedelta(days=days)


class WorkdayClient:
    """Workday blocks fast callers (HTTP 429) across all its customer sites, so calls are
    paced, retried once, and the whole Workday step has a time budget."""

    MAX_PAUSE = 20.0

    def __init__(self, session: requests.Session, pause: float = 8.0, budget_seconds: float = 420,
                 cooldown: float = 45.0, max_details: int = 25):
        self.s = session
        self.pause = pause
        self.cooldown = cooldown
        self.details_left = max_details
        self.deadline = time.monotonic() + budget_seconds

    def out_of_time(self) -> bool:
        return time.monotonic() > self.deadline

    def call(self, method: str, url: str, attempts: int = 2, **kw):
        last = None
        for attempt in range(attempts):
            if self.out_of_time():
                raise SourceError("skipped (Workday time budget used up)")
            retry_left = attempt < attempts - 1
            try:
                r = self.s.request(method, url, timeout=30, **kw)
            except requests.RequestException as e:
                last = f"{e.__class__.__name__} (busy)"
                if retry_left:
                    time.sleep(self.cooldown)
                continue
            time.sleep(self.pause)
            if r.status_code == 429 or r.status_code >= 500:
                last = f"HTTP {r.status_code} (busy)"
                # Being told "too fast": go slower for the rest of the run, then wait it out once.
                self.pause = min(self.pause * 1.5, self.MAX_PAUSE)
                if retry_left:
                    time.sleep(self.cooldown)
                continue
            if not r.ok:
                raise SourceError(f"HTTP {r.status_code}")
            try:
                return r.json()
            except ValueError:
                last = "non-JSON reply (busy)"
                if retry_left:
                    time.sleep(self.cooldown)
        raise SourceError(last or "failed")


def india_facet(facets: list, param: str = "") -> dict:
    """Finds a site's own country filter, e.g. {"locationCountry": ["c4f7…"]}. The name differs per company."""
    for f in facets or []:
        name = f.get("facetParameter") or param
        if "values" in f:
            found = india_facet(f["values"], name)
            if found:
                return found
        elif (f.get("descriptor") or "").strip().lower() == "india" and f.get("id") and name:
            return {name: [f["id"]]}
    return {}


def fetch_workday(co: dict, pages: int, client: WorkdayClient, now: datetime, max_age_days: int | None) -> list[RawJob]:
    """Newest jobs in India, using the site's own country filter; sites without one get a search for 'India'."""
    tenant, wd, site = co["tenant"], co["wd"], co["site"]
    base = f"https://{tenant}.{wd}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{tenant}/{site}"
    jobs, seen = [], set()

    def search(facets: dict, page: int) -> dict:
        return client.call("POST", f"{api}/jobs", headers={"Content-Type": "application/json"},
                           json={"appliedFacets": facets, "limit": 20, "offset": page * 20, "searchText": "" if facets else "India"})

    facets: dict = {}
    first = search(facets, 0)
    if (first.get("total") or 0) > 20 and (facets := india_facet(first.get("facets"))):
        try:
            first = search(facets, 0)           # filtered by country, newest first
        except SourceError:
            facets = {}
    for page in range(pages):
        try:
            data = first if page == 0 else search(facets, page)
        except SourceError:
            break
        posts = data.get("jobPostings") or []
        for p in posts:
            path = p.get("externalPath")
            if not path or path in seen:
                continue
            seen.add(path)
            job = RawJob(
                title=(p.get("title") or "").strip(),
                company=co["name"],
                location=p.get("locationsText") or "",
                url=f"{base}/{site}{path}",
                source=COMPANY_SITE,
                posted_at=workday_posted(p.get("postedOn", ""), now),
                mode_hint=p.get("remoteType") or "",
                max_age_days=max_age_days,
                detail_slow=True,
            )
            job.detail = _workday_detail(job, client, f"{api}{path}")
            jobs.append(job)
        if len(posts) < 20:
            break
    return jobs


def _workday_detail(job: RawJob, client: WorkdayClient, url: str) -> Callable[[], None]:
    def load() -> None:
        # Detail pages: capped in number, a little extra time each, no retry if Workday is busy.
        if client.details_left <= 0:
            return
        client.details_left -= 1
        client.deadline = max(client.deadline, time.monotonic() + 40)
        try:
            info = (client.call("GET", url, attempts=1) or {}).get("jobPostingInfo") or {}
        except SourceError:
            return
        job.description = html_to_text(info.get("jobDescription"))
        locs = [info.get("location") or ""] + list(info.get("additionalLocations") or [])
        job.location = ", ".join(x for x in dict.fromkeys(locs) if x) or job.location
        job.country = (info.get("country") or {}).get("descriptor", "")
        job.mode_hint = info.get("remoteType") or job.mode_hint
        if info.get("startDate"):
            job.posted_at = parse_iso(info["startDate"] + "T00:00:00+05:30") or job.posted_at
        if info.get("externalUrl"):
            job.url = info["externalUrl"]
    return load


# --------------------------------------------------------------------------- Eightfold (newest first, 10 per page)

def fetch_eightfold(co: dict, session: requests.Session, oldest: datetime) -> list[RawJob]:
    base, domain = f"https://{co['host']}", co["domain"]
    out, seen = [], set()
    for start in range(0, 10 * co.get("max_pages", 30), 10):
        params = {"domain": domain, "query": co.get("query", ""), "location": "India", "start": start, "sort_by": "timestamp"}
        try:
            data = get_json(session, f"{base}/api/pcsx/search", params=params).get("data") or {}
        except SourceError:
            if start == 0:
                raise
            break
        posts = data.get("positions") or []
        fresh = 0
        for p in posts:
            posted = datetime.fromtimestamp(p["postedTs"], tz=timezone.utc) if p.get("postedTs") else None
            if posted is None or posted >= oldest:
                fresh += 1
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            job = RawJob(
                title=(p.get("name") or "").strip(),
                company=co["name"],
                location=" / ".join(p.get("locations") or p.get("standardizedLocations") or []),
                url=f"{base}{p.get('positionUrl') or '/careers/job/' + str(p['id'])}",
                source=COMPANY_SITE,
                posted_at=posted,
                mode_hint=p.get("workLocationOption") or "",
                country="India",
            )
            job.detail = _eightfold_detail(job, session, base, domain, p["id"])
            out.append(job)
        if not posts or not fresh or start + 10 >= (data.get("count") or 0):
            break
    return out


def _eightfold_detail(job: RawJob, session: requests.Session, base: str, domain: str, pid) -> Callable[[], None]:
    def load() -> None:
        try:
            d = get_json(session, f"{base}/api/pcsx/position_details",
                         params={"position_id": pid, "domain": domain, "hl": "en"}).get("data") or {}
        except SourceError:
            return
        job.description = html_to_text(d.get("jobDescription"))
        job.url = d.get("publicUrl") or job.url
    return load


# --------------------------------------------------------------------------- Oracle Recruiting Cloud

def fetch_oracle(co: dict, session: requests.Session, oldest: datetime) -> list[RawJob]:
    api = f"https://{co['host']}/hcmRestApi/resources/latest"
    site = co["site"]
    out = []
    for offset in range(0, 100 * co.get("max_pages", 3), 100):
        finder = (f"findReqs;siteNumber={site},selectedLocationsFacet={co['location_id']},"
                  f"limit=100,offset={offset},sortBy=POSTING_DATES_DESC")
        data = get_json(session, f"{api}/recruitingCEJobRequisitions",
                        params={"onlyData": "true", "expand": "requisitionList.secondaryLocations", "finder": finder})
        item = (data.get("items") or [{}])[0]
        posts = item.get("requisitionList") or []
        last = None
        for p in posts:
            last = parse_iso(p.get("PostedDate")) or last
            locs = [p.get("PrimaryLocation") or ""] + [s.get("Name") or "" for s in p.get("secondaryLocations") or []]
            job = RawJob(
                title=(p.get("Title") or "").strip(),
                company=co["name"],
                location=" / ".join(x for x in dict.fromkeys(locs) if x),
                url=f"https://{co['host']}/hcmUI/CandidateExperience/en/sites/{site}/job/{p['Id']}",
                source=COMPANY_SITE,
                posted_at=parse_iso(p.get("PostedDate")),
                mode_hint=p.get("WorkplaceType") or "",
                country="India",
            )
            job.detail = _oracle_detail(job, session, api, site, p["Id"])
            out.append(job)
        if len(posts) < 100 or (last and last < oldest):
            break
    return out


def _oracle_detail(job: RawJob, session: requests.Session, api: str, site: str, rid: str) -> Callable[[], None]:
    def load() -> None:
        try:
            data = get_json(session, f"{api}/recruitingCEJobRequisitionDetails",
                            params={"onlyData": "true", "expand": "all", "finder": f'ById;Id="{rid}",siteNumber={site}'})
        except SourceError:
            return
        d = (data.get("items") or [{}])[0]
        job.description = "\n".join(t for t in (html_to_text(d.get(k)) for k in (
            "ShortDescriptionStr", "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr")) if t)
        # Some companies only say "India" in the list; the detail page has the office's city.
        towns = [w.get("TownOrCity") for w in d.get("workLocation") or [] if w.get("TownOrCity")]
        if towns:
            job.location = " / ".join(dict.fromkeys([job.location] + towns))
    return load


# --------------------------------------------------------------------------- TalentBrew (Synopsys, Arm)

_TB_ITEM = re.compile(r'<a\b[^>]*href="(/job/[^"]+)"[^>]*data-job-id="\d+"[^>]*>(.*?)</li>', re.S)
_TB_LOCATION = re.compile(r'<span class="(?:job-)?location">(.*?)</span>', re.S)
_TB_POSTED = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_LD_JSON = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


def fetch_talentbrew(co: dict, session: requests.Session) -> list[RawJob]:
    base = f"https://{co['host']}"
    out, seen = [], set()
    for page in range(1, co.get("max_pages", 4) + 1):
        data = get_json(session, f"{base}/search-jobs/results", headers={"X-Requested-With": "XMLHttpRequest"}, params={
            "ActiveFacetID": 0, "CurrentPage": page, "RecordsPerPage": 100, "Keywords": "India", "SortCriteria": 0,
            "SortDirection": 1, "SearchType": 1, "ResultsType": 0,
            "SearchResultsModuleName": "Search Results", "SearchFiltersModuleName": "Search Filters"})
        items = _TB_ITEM.findall(data.get("results") or "")
        for href, body in items:
            if href in seen:
                continue
            seen.add(href)
            title = re.split(r"</a>|</h2>|<h2>", body.replace("<h2>", "", 1))[0]
            loc = _TB_LOCATION.search(body)
            date = _TB_POSTED.search(body)
            job = RawJob(
                title=html_to_text(title),
                company=co["name"],
                location=html_to_text(loc.group(1)) if loc else "",
                url=base + html.unescape(href),
                source=COMPANY_SITE,
                posted_at=datetime(int(date.group(3)), int(date.group(1)), int(date.group(2)), tzinfo=timezone.utc) if date else None,
            )
            job.detail = _talentbrew_detail(job, session)
            out.append(job)
        if len(items) < 100:
            break
    if not out:
        raise SourceError("no jobs found on the page (layout may have changed)")
    return out


def _talentbrew_detail(job: RawJob, session: requests.Session) -> Callable[[], None]:
    def load() -> None:
        try:
            r = session.get(job.url, headers={"Accept": "text/html"}, timeout=30)
        except requests.RequestException:
            return
        for block in _LD_JSON.findall(r.text if r.ok else ""):
            try:
                d = json.loads(block, strict=False)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("@type") == "JobPosting":
                job.description = html_to_text(d.get("description"))
                job.posted_at = parse_iso(d.get("datePosted")) or job.posted_at
                return
    return load


# --------------------------------------------------------------------------- Greenhouse / Lever / Ashby

def fetch_greenhouse(co: dict, session: requests.Session) -> list[RawJob]:
    data = get_json(session, f"https://boards-api.greenhouse.io/v1/boards/{co['slug']}/jobs", params={"content": "true"})
    return [RawJob(
        title=(j.get("title") or "").strip(),
        company=co["name"],
        location=(j.get("location") or {}).get("name") or "",
        url=j.get("absolute_url") or "",
        source=COMPANY_SITE,
        posted_at=parse_iso(j.get("first_published") or j.get("updated_at")),
        description=html_to_text(j.get("content")),
    ) for j in data.get("jobs", [])]


def fetch_lever(co: dict, session: requests.Session) -> list[RawJob]:
    out = []
    for j in get_json(session, f"https://api.lever.co/v0/postings/{co['slug']}", params={"mode": "json"}):
        cats = j.get("categories") or {}
        locs = [cats.get("location") or ""] + list(cats.get("allLocations") or [])
        parts = [j.get("descriptionPlain") or ""]
        for block in j.get("lists") or []:
            parts.append(f"{block.get('text', '')}\n{html_to_text(block.get('content'))}")
        parts.append(j.get("additionalPlain") or "")
        created = j.get("createdAt")
        out.append(RawJob(
            title=(j.get("text") or "").strip(),
            company=co["name"],
            location=" / ".join(x for x in dict.fromkeys(locs) if x),
            url=j.get("hostedUrl") or "",
            source=COMPANY_SITE,
            posted_at=datetime.fromtimestamp(created / 1000, tz=timezone.utc) if created else None,
            description="\n".join(p for p in parts if p).strip(),
            mode_hint=j.get("workplaceType") or "",
            country=j.get("country") or "",
        ))
    return out


def fetch_ashby(co: dict, session: requests.Session) -> list[RawJob]:
    out = []
    for j in get_json(session, f"https://api.ashbyhq.com/posting-api/job-board/{co['slug']}").get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
        address = ((j.get("address") or {}).get("postalAddress") or {})
        out.append(RawJob(
            title=(j.get("title") or "").strip(),
            company=co["name"],
            location=" / ".join(x for x in dict.fromkeys(locs) if x),
            url=j.get("jobUrl") or "",
            source=COMPANY_SITE,
            posted_at=parse_iso(j.get("publishedAt")),
            description=j.get("descriptionPlain") or "",
            mode_hint=j.get("workplaceType") or "",
            country=address.get("addressCountry") or "",
        ))
    return out


# --------------------------------------------------------------------------- SmartRecruiters

def fetch_smartrecruiters(co: dict, session: requests.Session) -> list[RawJob]:
    cid = co["slug"]
    out, seen = [], set()
    for q in co.get("queries", [""]):          # big employers: a few searches instead of everything
        data = get_json(session, f"https://api.smartrecruiters.com/v1/companies/{cid}/postings",
                        params={"country": "in", "q": q, "limit": 100})
        for p in data.get("content", []):
            if p.get("id") in seen:
                continue
            seen.add(p.get("id"))
            loc = p.get("location") or {}
            job = RawJob(
                title=(p.get("name") or "").strip(),
                company=co["name"],
                location=loc.get("fullLocation") or ", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x),
                url=f"https://jobs.smartrecruiters.com/{cid}/{p.get('id')}",
                source=COMPANY_SITE,
                posted_at=parse_iso(p.get("releasedDate")),
                mode_hint="remote" if loc.get("remote") else "hybrid" if loc.get("hybrid") else "",
                country=loc.get("country") or "",
            )
            job.detail = _sr_detail(job, session, p.get("ref"))
            out.append(job)
    return out


def _sr_detail(job: RawJob, session: requests.Session, ref: str | None) -> Callable[[], None]:
    def load() -> None:
        if not ref:
            return
        try:
            d = get_json(session, ref)
        except SourceError:
            return
        sections = ((d.get("jobAd") or {}).get("sections") or {})
        job.description = "\n".join(html_to_text((sections.get(k) or {}).get("text"))
                                    for k in ("jobDescription", "qualifications", "additionalInformation"))
        if d.get("applyUrl"):
            job.apply_options = [{"name": COMPANY_SITE, "url": d["applyUrl"], "direct": True}]
    return load


# --------------------------------------------------------------------------- Zoho Recruit (RSS)

def fetch_zoho(co: dict, session: requests.Session) -> list[RawJob]:
    r = session.get(f"https://{co['host']}/jobs/Careers/rss", headers={"Accept": "application/rss+xml"}, timeout=30)
    if not r.ok:
        raise SourceError(f"HTTP {r.status_code}")
    if b"<!DOCTYPE" in r.content[:2000] or b"<!ENTITY" in r.content:
        raise SourceError("unexpected feed format")
    try:
        items = ET.fromstring(r.content).iter("item")
    except ET.ParseError:
        raise SourceError("no RSS feed (the company may have no openings listed)")
    out = []
    for it in items:
        text = html_to_text(it.findtext("description"))
        loc = re.search(r"Location: *([^\n]*)", text)
        date = it.findtext("pubDate")
        try:
            posted = parsedate_to_datetime(date) if date else None
        except ValueError:
            posted = None
        out.append(RawJob(
            title=(it.findtext("title") or "").strip(),
            company=co["name"],
            location=loc.group(1).strip() if loc else "",
            url=(it.findtext("link") or "").strip(),
            source=COMPANY_SITE,
            posted_at=posted,
            description=text,
        ))
    return out


# --------------------------------------------------------------------------- JSearch (Google Jobs)

JSEARCH_URL = "https://jsearch.p.rapidapi.com/search-v2"


def fetch_jsearch(queries: list[str], date_posted: str, api_key: str, session: requests.Session):
    """Returns (jobs, remaining_quota, errors). A used-up quota (HTTP 429) is not fatal: company pages carry on."""
    headers = {"X-RapidAPI-Key": api_key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"}
    jobs, errors, remaining = [], [], None
    for query in queries:
        params = {"query": query, "num_pages": "1", "country": "in", "date_posted": date_posted, "language": "en"}
        try:
            r = session.get(JSEARCH_URL, params=params, headers=headers, timeout=60)
        except requests.RequestException as e:
            errors.append(f"JSearch '{query}': {e.__class__.__name__}")
            continue
        remaining = r.headers.get("X-RateLimit-Requests-Remaining", remaining)
        if not r.ok:
            errors.append(f"JSearch '{query}': HTTP {r.status_code}"
                          + (" (monthly free calls used up)" if r.status_code == 429 else ""))
            if r.status_code in (401, 403, 429):
                break   # bad key or monthly quota used up: stop wasting calls
            continue
        try:
            data = r.json().get("data") or {}
        except ValueError:
            errors.append(f"JSearch '{query}': non-JSON reply")
            continue
        items = data.get("jobs", []) if isinstance(data, dict) else data
        for j in items:
            options = [{"name": o.get("publisher") or "Apply", "url": o.get("apply_link"), "direct": bool(o.get("is_direct"))}
                       for o in (j.get("apply_options") or []) if o.get("apply_link")]
            if not options and j.get("job_apply_link"):
                options = [{"name": j.get("job_publisher") or "Apply", "url": j["job_apply_link"],
                            "direct": bool(j.get("job_apply_is_direct"))}]
            city_state = ", ".join(x for x in (j.get("job_city"), j.get("job_state")) if x)
            jobs.append(RawJob(
                title=(j.get("job_title") or "").strip(),
                company=(j.get("employer_name") or "").strip(),
                location=j.get("job_location") or city_state,
                url=j.get("job_apply_link") or "",
                source=j.get("job_publisher") or "Job board",
                posted_at=parse_iso(j.get("job_posted_at_datetime_utc")),
                description=j.get("job_description") or "",
                is_remote=j.get("job_is_remote"),
                country=j.get("job_country") or "",
                salary=j.get("job_salary_string") or "",
                apply_options=options,
            ))
    return jobs, (int(remaining) if str(remaining or "").isdigit() else None), errors
