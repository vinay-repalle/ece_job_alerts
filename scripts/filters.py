"""Matching rules (config/search.json + profiles/*.json) and the labels shown in the app and alerts."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta

from sources import COMPANY_SITE, RawJob

# Experience phrases: "2-4 years", "2 to 4 yrs", "3+ years", "minimum 2 years", "2 years of experience"
_YEARS = r"(?:years?|yrs?)"
_DASHES = re.compile("[\u2010-\u2015\u2212~]")          # all kinds of dashes → "-" before matching
_EXP_RANGE = re.compile(rf"(\d{{1,2}})(?:\.\d)?\s*\+?\s*{_YEARS}?\s*(?:-|to)\s*(\d{{1,2}})\s*\+?\s*{_YEARS}", re.I)
_EXP_FIELD = re.compile(rf"experience(?: required| range| level)?(?: \(?in {_YEARS}\)?)?\s*[:=-]\s*(\d{{1,2}})\s*(?:-|to)\s*(\d{{1,2}})\b", re.I)
_EXP_PLUS = re.compile(rf"(\d{{1,2}})\s*(?:\+|or more|and above|plus)\s*{_YEARS}", re.I)
_EXP_MIN = re.compile(rf"(?:minimum|min\.?|at\s*least|atleast|over|more than)\s*(?:of\s*)?(\d{{1,2}})\s*\+?\s*{_YEARS}", re.I)
_EXP_SINGLE = re.compile(rf"(\d{{1,2}})\s*\+?\s*{_YEARS}['’]?\s+(?:(?:[\w/&,-]+\s+){{0,6}}?(?:experience|exp\b)|(?:of|in|with)\s)", re.I)
_EXP_CONTEXT = re.compile(r"experience|\bexp\b|relevant|engineering|related field|skills|require|hands[- ]on|industry|qualif|bachelor|master|b\.?\s?tech|b\.?\s?e\b|degree", re.I)
_YEAR_LIST = re.compile(r"\b(20[12]\d)\b(?:\s*(?:-|–|to|/|,|&|and|or)\s*(20[12]\d|\d\d)\b)*", re.I)
_BATCH = re.compile(r"batch|pass(?:ed|ing)?[- ]?outs?|passed? (?:in|out)|graduat(?:ed|ing|es?|ion)|year of passing|\byop\b", re.I)

# Apply links that go straight to an employer's own careers system.
_COMPANY_HOSTS = re.compile(
    r"myworkdayjobs|greenhouse\.io|lever\.co|smartrecruiters|ashbyhq|icims|taleo|successfactors|eightfold\.ai|"
    r"oraclecloud|workable|bamboohr|zohorecruit|//careers?\.|/careers?/", re.I)
_MULTI_LOCATION = re.compile(r"\d+\s+locations", re.I)
_SENTENCE = re.compile(r"[.!?\n;•]+(?=\s|$)|\n|\bbut\b|\bhowever\b", re.I)

_COMPANY_NOISE = "pvt|private|ltd|limited|inc|llc|llp|corp|corporation|co|india|technologies|technology|solutions|services|systems|group|semiconductors?|electronics|networks|r&d|r|d|research|institute|the"
_TITLE_NOISE = "bangalore|bengaluru|hyderabad|secunderabad|chennai|pune|telangana|karnataka|india|remote|hybrid|onsite|on site|wfh|urgent|hiring|immediate joiners?"


def _rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


def _norm(text: str, drop_words: str = "") -> str:
    text = re.sub(r"\(.*?\)|\[.*?\]", " ", (text or "").lower())
    text = re.sub(r"[^a-z0-9+#&]+", " ", text)
    if drop_words:
        text = re.sub(rf"\b(?:{drop_words})\b", " ", text)
    return " ".join(text.replace("&", " ").split())


class Rules:
    def __init__(self, cfg: dict, profiles: list[dict], companies: list[dict]):
        self.cfg = cfg
        self.profiles = [{
            **p,
            "main_re": _rx(p["main_title"]),
            "other_re": _rx(p["other_title"]),
            "my_skills": set(p["skills"]),
        } for p in profiles]
        exp = cfg["experience"]
        self.max_min_years = exp["max_min_years"]
        self.batch_year = exp["batch_year"]
        self.fresher = _rx(exp["fresher"])
        self.title_exclude = _rx(cfg["title_exclude"])
        self.not_ece = _rx(cfg["title_not_ece"])
        self.ece = _rx(cfg["ece_signals"])
        self.ece_needed = cfg["ece_signals_needed"]
        self.cities = [(name, c["rank"], _rx(c["pattern"])) for name, c in cfg["locations"].items() if not name.startswith("_")]
        self.city_rank = {name: rank for name, rank, _ in self.cities}
        self.india = _rx(cfg["india_pattern"])
        wm = cfg["work_mode"]
        self.remote_short, self.remote_long = _rx(wm["remote_short"]), _rx(wm["remote_long"])
        self.hybrid, self.office = _rx(wm["hybrid"]), _rx(wm["office"])
        self.shift = _rx(cfg["shift_pattern"])
        self.money = _rx(cfg["money_pattern"])
        self.placement = _rx(cfg["placement_pattern"])
        self.contact = _rx(cfg["contact_pattern"])
        self.negation = _rx(cfg["negation_pattern"])
        self.training_company = _rx(cfg["training_company_pattern"])
        self.training_about = _rx(cfg["training_about_pattern"])
        self.bond = _rx(cfg["bond_pattern"])
        self.training_job = _rx(cfg["training_job_pattern"])
        self.boards = [b.lower() for b in cfg["trusted_boards"]]
        self.skills = {name: _rx(p) for name, p in cfg["skills"].items()}
        unknown = {s for p in profiles for s in p["skills"]} - set(self.skills)
        if unknown:
            raise SystemExit(f"profiles use skills missing from config/search.json: {', '.join(sorted(unknown))}")
        # Trusted employers, for jobs that come through a job board. Whole-word match on the start of the name,
        # so "Intel" covers "Intel Technology India Pvt Ltd" but not "Intelligent Staffing".
        names = {_norm(n) for co in companies for n in [co["name"], *co.get("aliases", [])]}
        self.trusted_re = re.compile(r"^(?:" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")\b")

    # ------------------------------------------------------------ role
    def roles(self, job: RawJob) -> dict[str, str]:
        """Cheap title-only check: {"pd": "main", "wireless": "other"}. Empty = not for anyone."""
        title = job.title or ""
        if not title or self.title_exclude.search(title):
            return {}
        out = {}
        for p in self.profiles:
            if job.company_lists and not set(job.company_lists) & set(p["company_lists"]):
                continue
            if p["main_re"].search(title):
                out[p["id"]] = "main"
            elif p["other_re"].search(title) and not self.not_ece.search(title):
                out[p["id"]] = "other"
        # A job that is one role's main target is not an "other ECE" job for someone else.
        if "main" in out.values():
            out = {k: v for k, v in out.items() if v == "main"}
        return out

    def is_ece(self, job: RawJob, roles: dict[str, str]) -> bool:
        """Titles like 'Design Engineer' or 'Graduate Engineer Trainee' also exist in civil, mechanical and pure software."""
        found = {m.group(0).lower() for m in self.ece.finditer(f"{job.title}\n{job.description}")}
        sure = "main" in roles.values() or (job.source == COMPANY_SITE and "semiconductor" in job.company_lists)
        if sure and not job.description:
            return True                             # the detail page didn't load: don't hide a chip company's own post
        return len(found) >= (1 if sure else self.ece_needed)

    # ------------------------------------------------------------ location / mode
    def cities_in(self, text: str) -> list[str]:
        return [name for name, _, rx in self.cities if rx.search(text or "")]

    def location_maybe(self, job: RawJob) -> bool:
        """Before spending a detail call: could this job be in one of our cities or remote-India?"""
        if job.detail is None or job.detail_done:
            return True
        loc = (job.location or "").strip()
        return bool(self.cities_in(f"{job.title} {loc}") or _MULTI_LOCATION.search(loc)
                    or self.remote_short.search(f"{job.title} {loc} {job.mode_hint}") or loc.lower() in ("", "india", "remote"))

    def work_mode(self, job: RawJob) -> str:
        hint = (job.mode_hint or "").lower()
        if "hybrid" in hint or "flexible" in hint:
            return "Hybrid"
        if "remote" in hint and "non" not in hint:
            return "Remote"
        if "site" in hint or "office" in hint:
            return "Office"
        head = f"{job.title} {job.location}"
        if self.hybrid.search(head):
            return "Hybrid"
        if job.is_remote is True or self.remote_short.search(head):
            return "Remote"
        desc = job.description or ""
        if self.hybrid.search(desc):
            return "Hybrid"
        if self.remote_long.search(desc):
            return "Remote"
        if self.office.search(desc) or self.office.search(head):
            return "Office"
        return "Not stated"

    def location_for(self, job: RawJob, profile: dict, mode: str) -> str | None:
        cities = [c for c in self.cities_in(f"{job.title} {job.location}") if c in profile["locations"]]
        if cities:
            return " / ".join(cities)
        in_india = bool(self.india.search(job.location or "")) or (job.country or "").strip().lower() in ("in", "india")
        if mode == "Remote" and in_india and profile.get("remote_ok"):
            return "Remote (India)"
        return None

    # ------------------------------------------------------------ experience
    def experience(self, title: str, desc: str) -> dict:
        title, desc = _DASHES.sub("-", title or ""), _DASHES.sub("-", (desc or "")[:12000])
        fresher = bool(self.fresher.search(title) or self.fresher.search(desc))
        for in_title, text in ((True, title), (False, desc)):
            cands = []
            for rx in (_EXP_RANGE, _EXP_FIELD, _EXP_PLUS, _EXP_MIN, _EXP_SINGLE):
                for m in rx.finditer(text):
                    lo = int(m.group(1))
                    hi = int(m.group(2)) if rx in (_EXP_RANGE, _EXP_FIELD) else None
                    if lo > 15 or (hi is not None and not lo <= hi <= 20):
                        continue
                    around = text[max(0, m.start() - 90):m.end() + 90]
                    if in_title or _EXP_CONTEXT.search(around):
                        cands.append((m.start(), 0 if hi is not None else 1, lo, hi))
            if cands:
                _, _, lo, hi = min(cands, key=lambda c: c[:2])     # first mention is usually the main requirement
                if self.fresher.search(title) and lo > 0:
                    break                                          # "Graduate Trainee" beats a number deep in the text
                fresher = (fresher and lo <= 1) or lo == 0
                label = f"{lo}–{hi} yrs" if hi is not None else f"{lo}+ yrs"
                return {"min": lo, "max": hi, "text": label + (" · freshers ok" if fresher else ""), "fresher": fresher}
        if fresher:
            return {"min": 0, "max": 1, "text": "Fresher", "fresher": True}
        return {"min": None, "max": None, "text": "", "fresher": False}

    def wrong_batch(self, title: str, desc: str) -> bool:
        """True when the post names graduation years and ours isn't one of them ("2027 batch only")."""
        years: set[int] = set()
        text = f"{title}\n{desc or ''}"
        for m in _YEAR_LIST.finditer(text):
            if not _BATCH.search(text[max(0, m.start() - 40):m.end() + 40]):
                continue
            found = [int(y) if len(y) == 4 else 2000 + int(y) for y in re.findall(r"\d{4}|\d{2}", m.group(0))]
            if re.search(r"-|–|\bto\b", m.group(0)) and len(found) == 2:
                found = list(range(min(found), max(found) + 1))
            years.update(found)
        return bool(years) and self.batch_year not in years and max(years) >= self.batch_year - 2

    # ------------------------------------------------------------ safety
    def has_bond(self, text: str) -> bool:
        """The post asks you to stay for a fixed time. "No bond" doesn't count."""
        text = _DASHES.sub("-", text or "")
        return any(self.bond.search(s or "") and not self.negation.search(self.bond.sub(" ", s)) for s in _SENTENCE.split(text))

    def is_training_institute(self, job: RawJob) -> bool:
        """A course seller posting as an employer: known by its name, or by how it describes itself."""
        return bool(self.training_company.search(job.company or "")
                    or (not self.is_trusted_company(job.company) and self.training_about.search(job.description or "")))

    def recheck(self, rec: dict) -> bool:
        """Applies today's safety rules to a job saved on an earlier day (only its short text is kept). False = remove it."""
        job = RawJob(title=rec["title"], company=rec["company"], location=rec["location"], url=rec["apply_url"],
                     source=rec["source"], posted_at=None, description=rec["snippet"])
        rec["bond"] = bool(rec.get("bond")) or self.has_bond(f"{job.title}\n{job.description}")
        return not self.asks_money(job, official=rec["trust"] == "company")

    def asks_money(self, job: RawJob, official: bool) -> bool:
        """Any fee, deposit, pay-after-placement or placement course. Anti-fraud notices don't count."""
        if not official and self.is_training_institute(job):
            return True
        patterns = [self.money] if official else [self.money, self.placement, self.contact]
        for sentence in _SENTENCE.split(f"{job.title}\n{job.description}"):
            for rx in patterns:
                # Look for "never / not / beware" outside the matched words, so "no cost EMI" doesn't excuse itself.
                if rx.search(sentence or "") and not self.negation.search(rx.sub(" ", sentence)):
                    return True
        return False

    def is_trusted_company(self, name: str) -> bool:
        return bool(self.trusted_re.match(_norm(name)))

    # ------------------------------------------------------------ links
    def _tier(self, opt: dict) -> tuple[int, int]:
        if opt.get("direct") or _COMPANY_HOSTS.search(opt.get("url") or ""):
            return (0, 0)
        name = (opt.get("name") or "").lower()
        for i, board in enumerate(self.boards):
            if board in name:
                return (1, i)
        return (2, 0)

    def links(self, job: RawJob) -> list[dict]:
        """Apply links, best first."""
        opts = job.apply_options or [{"name": job.source, "url": job.url, "direct": job.source == COMPANY_SITE}]
        seen, ranked = set(), []
        for o in sorted(opts, key=self._tier):
            if o.get("url") and o["url"] not in seen:
                seen.add(o["url"])
                ranked.append({"name": COMPANY_SITE if self._tier(o)[0] == 0 else o.get("name") or "Apply", "url": o["url"]})
        return ranked or [{"name": job.source, "url": job.url}]

    # ------------------------------------------------------------ output record
    @staticmethod
    def job_key(company: str, title: str) -> str:
        """Same company + same title. Used to spot the same job on a job board and on the company's own page."""
        return hashlib.sha1(f"{_norm(company, _COMPANY_NOISE)}|{_norm(title, _TITLE_NOISE)}".encode()).hexdigest()[:12]

    @classmethod
    def job_id(cls, job: RawJob) -> str:
        """Career pages often list several different openings all called "Engineer", so those also use the link."""
        key = cls.job_key(job.company, job.title)
        if job.source != COMPANY_SITE:
            return key
        return hashlib.sha1(f"{key}|{job.url.split('?')[0]}".encode()).hexdigest()[:12]

    def to_record(self, job: RawJob, roles: dict[str, str], locations: dict[str, str], exp: dict, mode: str,
                  now: datetime) -> dict:
        """One job. `roles` holds what differs per role: tier (main / other), score, ★ match."""
        official = job.source == COMPANY_SITE
        trust = "company" if official else "trusted" if self.is_trusted_company(job.company) else "verify"
        text = f"{job.title}\n{job.description}"
        skills = [name for name, rx in self.skills.items() if rx.search(text)]
        shift = bool(self.shift.search(text))
        links = self.links(job)

        base = {"company": 4, "trusted": 3, "verify": -3}[trust]
        base += 4 if exp["fresher"] else 0 if exp["min"] is None else 3 if exp["min"] == 0 else 2 if exp["min"] == 1 else 0
        if shift:
            base -= 2
        if job.posted_at and now - job.posted_at <= timedelta(days=1):
            base += 1

        per_role = {}
        for p in self.profiles:
            pid = p["id"]
            if pid not in locations:
                continue
            mine = [s for s in skills if s in p["my_skills"]]
            loc = locations[pid]
            rank = min((self.city_rank.get(c, 3) for c in loc.split(" / ")), default=3)
            main = roles[pid] == "main"
            score = base + (10 if main else 0) + {1: 3, 2: 1}.get(rank, 1) + min(3.0, 0.5 * len(mine))
            per_role[pid] = {
                "tier": roles[pid],
                "score": round(score, 1),
                "match": main and trust != "verify" and not shift and (exp["min"] is None or exp["min"] <= 1)
                         and len(mine) >= p.get("match_min_skills", 2),
            }

        desc = (job.description or "").strip()
        wanted = {s for p in self.profiles if p["id"] in per_role for s in p["my_skills"]}
        skills.sort(key=lambda s: s not in wanted)
        return {
            "id": self.job_id(job),
            "key": self.job_key(job.company, job.title),
            "title": job.title,
            "company": job.company,
            "location": max(locations.values(), key=len),
            "mode": mode,
            "roles": per_role,
            "score": max(r["score"] for r in per_role.values()),
            "exp_min": exp["min"],
            "exp_max": exp["max"],
            "exp_text": exp["text"],
            "posted_at": job.posted_at.isoformat(timespec="seconds") if job.posted_at else None,
            "source": COMPANY_SITE if official else links[0]["name"],
            "trust": trust,
            "apply_url": links[0]["url"],
            "links": links[:5],
            "shift": shift,
            "bond": self.has_bond(text),
            "training": bool(self.training_job.search(text)),
            "salary": job.salary or "",
            "skills": skills[:9],
            "snippet": desc[:520].rsplit(" ", 1)[0] + "…" if len(desc) > 520 else desc,
        }
