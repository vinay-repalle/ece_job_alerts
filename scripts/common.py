"""Shared helpers: .env loading, paths, config / profile loading, dates, HTTP session, HTML cleanup."""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "search.json"
COMPANIES_DIR = ROOT / "companies"
PROFILES_DIR = ROOT / "profiles"
JOBS_FILE = ROOT / "web" / "public" / "data" / "jobs.json"
IST = timezone(timedelta(hours=5, minutes=30))


def load_env(path: Path = ROOT / ".env") -> None:
    """Read KEY=VALUE lines from .env (local runs). Real env vars (GitHub Secrets) win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if value[:1] in ('"', "'"):
            value = value.strip('"').strip("'")
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()   # drop "  # comment" at the end of a line
        if value:
            os.environ.setdefault(key.strip(), value)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def parse_iso(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; job-alerts/1.0)",
        "Accept": "application/json",
    })
    return s


_BLOCK_TAGS = re.compile(r"(?i)<\s*(?:br|/p|/li|/div|/h\d|li|/tr)\b[^>]*>")
_ANY_TAG = re.compile(r"<[^>]+>")


def html_to_text(raw: str | None) -> str:
    """Turn job-description HTML (sometimes double-escaped) into plain text."""
    if not raw:
        return ""
    text = html.unescape(raw)
    text = _BLOCK_TAGS.sub("\n", text)
    text = _ANY_TAG.sub(" ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\u00a0\u200b]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip()


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def read_config(path: Path) -> dict:
    """Config files must be valid: stop with a clear message instead of running with half the rules."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"{path.relative_to(ROOT)} is missing")
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path.relative_to(ROOT)} is not valid JSON: {e}")


def load_profiles() -> list[dict]:
    profiles = [read_config(p) for p in PROFILES_DIR.glob("*.json")]
    if not profiles:
        raise SystemExit("no profiles found in profiles/")
    return sorted(profiles, key=lambda p: (p.get("order", 99), p["id"]))


def load_companies(profiles: list[dict]) -> list[dict]:
    """Companies from every list a profile uses. A company in two lists is fetched once."""
    merged: dict[str, dict] = {}
    for name in dict.fromkeys(n for p in profiles for n in p["company_lists"]):
        for co in read_config(COMPANIES_DIR / f"{name}.json")["companies"]:
            entry = merged.setdefault(co["name"].lower(), {**co, "lists": []})
            entry["lists"].append(name)
    return list(merged.values())


def app_url() -> str:
    """Public URL of the website (GitHub Pages)."""
    if os.environ.get("APP_URL"):
        return os.environ["APP_URL"].rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY", "vinay-repalle/ece_job_alerts")
    owner, name = repo.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"
