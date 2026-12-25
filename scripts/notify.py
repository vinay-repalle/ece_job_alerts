"""Send the daily alerts built from web/public/data/jobs.json: one Telegram message for the group, and optional emails.

Each channel is used only when its settings are present (see .env.example):
    Telegram: TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID (one group, a section per role)
    Email:    SMTP_USER + SMTP_PASSWORD + EMAIL_TO_<PROFILE ID> (e.g. EMAIL_TO_PD), optional EMAIL_BCC

Usage:
    python scripts/notify.py --preview         # print the messages, send nothing (email HTML saved to a temp file)
    python scripts/notify.py                   # send today's alerts on every channel that is set up
    python scripts/notify.py --only telegram   # just one channel (telegram | email)
    python scripts/notify.py --test            # marked as a test; emails go ONLY to the maintainer (EMAIL_BCC, else SMTP_USER)
    python scripts/notify.py --failure "msg"   # short 'run failed' alert, by email to EMAIL_BCC only (never to the group)
"""
from __future__ import annotations

import argparse
import html
import os
import smtplib
import ssl
import sys
import tempfile
from datetime import date
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

import requests

from common import CONFIG_FILE, JOBS_FILE, app_url, load_env, load_json, read_config

APP_NAME = "ECE Job Alerts"
TELEGRAM_LIMIT = 4000   # Telegram allows 4096 characters; keep a margin
FEE_TIP = "A real employer never asks you to pay a fee."


def esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def run_day(run: dict) -> str:
    return date.fromisoformat(run["date"]).strftime("%a, %d %b") if run.get("date") else ""


def role_url(role: dict) -> str:
    return f"{app_url()}?role={role['id']}"


def new_jobs(data: dict, role_id: str) -> list[dict]:
    """Today's jobs for one role, best first. Openings with the same title at the same company become one line."""
    new_ids = set((data.get("run") or {}).get("new_ids") or [])
    mine = [j for j in data.get("jobs", []) if j["id"] in new_ids and role_id in j["roles"]]
    mine.sort(key=lambda j: j["roles"][role_id]["score"], reverse=True)
    out: dict[str, dict] = {}
    for j in mine:
        if j["key"] in out:
            out[j["key"]]["more"] += 1
        else:
            out[j["key"]] = {**j, "more": 0}
    return list(out.values())


def total(jobs: list[dict]) -> int:
    return sum(1 + j["more"] for j in jobs)


def meta_line(job: dict) -> str:
    mode = job["mode"] if job.get("mode") in ("Remote", "Hybrid") and "Remote" not in job["location"] else ""
    return " · ".join(x for x in (job.get("location"), mode, job.get("exp_text")) if x)


def flags(job: dict) -> list[str]:
    return [text for on, text in ((job["trust"] == "verify", "⚠️ verify first"), (job.get("bond"), "📝 bond"), (job.get("training"), "🎓 training + job"),
                                  (job.get("shift"), "🌙 shifts")) if on]


# ------------------------------------------------------------------ Telegram
def _telegram_job(i: int, j: dict, role_id: str) -> str:
    star = "★ " if j["roles"][role_id]["match"] else ""
    more = f" (+{plural(j['more'], 'similar opening')})" if j["more"] else ""
    # Some companies call every opening just "Engineer": add a few skills so the line says something.
    if len(j["title"].split()) < 2 and j["skills"]:
        more = f" ({esc(', '.join(j['skills'][:3]))}){more}"
    where = "company site" if j["trust"] == "company" else j["source"]
    tail = " · ".join([f'<a href="{esc(j["apply_url"])}">Apply</a> ({esc(where)})', *map(esc, flags(j))])
    return f"{i}. {star}<b>{esc(j['title'][:90])}</b> — {esc(j['company'][:50])}{more}\n    📍 {esc(meta_line(j))}\n    {tail}"


def _telegram_section(role: dict, jobs: list[dict], n: int) -> str:
    head = f"{role['emoji']} <b>{esc(role['label'])}</b>"
    if not jobs:
        return f"{head}\nNo new jobs today."
    main = [j for j in jobs if j["roles"][role["id"]]["tier"] == "main"]
    shown = jobs[:n]                                   # main-role jobs always score above other ECE jobs
    lines = [f"{head} · {total(jobs)} new"]
    other_started = False
    for i, j in enumerate(shown, 1):
        if j["roles"][role["id"]]["tier"] != "main" and not other_started:
            other_started = True
            lines.append("<i>Related ECE jobs (other jobs ECE freshers can apply for)</i>" if main else
                         f"<i>No {esc(role['label'])} jobs today. Related ECE jobs you can apply for:</i>")
        lines.append(_telegram_job(i, j, role["id"]))
    left = total(jobs) - total(shown)
    if left > 0:
        lines.append(f'<a href="{esc(role_url(role))}">…and {left} more in the app</a>')
    return "\n".join(lines)


def build_telegram(data: dict, top_n: int, test: bool = False) -> str:
    run = data.get("run") or {}
    per_role = [(role, new_jobs(data, role["id"])) for role in data["roles"]]
    head = f"🔎 <b>{APP_NAME}</b> · {run_day(run)}" + ("  <i>(test)</i>" if test else "")
    foot = f'📱 <a href="{esc(app_url())}">Open the app</a> to filter, save and track\n<i>{FEE_TIP}</i>'

    def render(n: int) -> str:
        if not any(jobs for _, jobs in per_role):
            return f"{head}\n\nNo new matching jobs today. The app still has the recent ones.\n\n{foot}"
        return "\n\n".join([head, *(_telegram_section(role, jobs, n) for role, jobs in per_role), foot])

    n = top_n
    while len(render(n)) > TELEGRAM_LIMIT and n > 1:   # one message only: show fewer per section if it's too long
        n -= 1
    return render(n)


def send_telegram(text: str) -> bool | None:
    """True = sent, False = failed, None = Telegram isn't set up."""
    token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("Telegram not set up (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID) — skipped.")
        return None
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30, json={
            "chat_id": chat_id, "text": text, "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}})
        res = r.json()
    except (requests.RequestException, ValueError) as e:
        print(f"Could not reach Telegram ({e.__class__.__name__}).")   # never print the URL: it holds the token
        return False
    if res.get("ok"):
        print("Telegram message sent.")
        return True
    if (res.get("parameters") or {}).get("migrate_to_chat_id"):
        print("Telegram upgraded the group, so its id changed. Get the new id and update TELEGRAM_CHAT_ID.")
    else:
        print(f"Telegram refused the message: {res.get('description')}")
    return False


# ------------------------------------------------------------------ email (optional)
C = {"text": "#17212b", "muted": "#5c6875", "line": "#dfe5ea", "bg": "#f4f6f8", "card": "#ffffff", "accent": "#0f6e84",
     "good": "#0f7b4f", "good_soft": "#e3f5ec", "warn": "#9a5b00", "warn_soft": "#fff1d6", "chip": "#edf1f4"}
FONT = "system-ui,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def _tag(text: str, fg: str, bg: str) -> str:
    return (f'<span style="display:inline-block;font-size:12px;font-weight:600;line-height:18px;padding:1px 8px;'
            f'border-radius:999px;color:{fg};background:{bg};margin:0 4px 4px 0">{esc(text)}</span>')


def _email_card(j: dict, role: dict) -> str:
    info = j["roles"][role["id"]]
    tags = [_tag("★ Good match", "#ffffff", C["good"])] if info["match"] else []
    tags.append(_tag("✓ Company site", C["good"], C["good_soft"]) if j["trust"] == "company" else _tag(j["source"], C["muted"], C["chip"]))
    tags.append(_tag(role["label"] if info["tier"] == "main" else "Related ECE", C["muted"], C["chip"]))
    tags += [_tag(f, C["warn"], C["warn_soft"]) for f in flags(j)]
    more = f" (+{plural(j['more'], 'similar opening')})" if j["more"] else ""
    url = esc(j["apply_url"])
    return f"""
        <tr><td style="padding:0 0 12px">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{C['card']};border:1px solid {C['line']};border-radius:12px">
            <tr><td style="padding:14px 16px">
              <div style="margin:0 0 4px">{''.join(tags)}</div>
              <a href="{url}" style="font-size:16px;line-height:1.3;font-weight:700;color:{C['text']};text-decoration:none">{esc(j['title'])}</a>
              <div style="font-size:14px;font-weight:600;color:{C['muted']};margin:3px 0 4px">{esc(j['company'])}{more}</div>
              <div style="font-size:13.5px;color:{C['text']};margin:0 0 12px">📍 {esc(meta_line(j))}</div>
              <a href="{url}" style="display:inline-block;background:{C['accent']};color:#ffffff;text-decoration:none;font-weight:600;font-size:14px;padding:9px 20px;border-radius:8px">Apply ↗</a>
            </td></tr>
          </table>
        </td></tr>"""


def build_email(data: dict, role: dict, top_n: int, test: bool) -> tuple[str, str, str] | None:
    """(subject, plain text, html) for one role, or None when there's nothing new (no email on quiet days)."""
    jobs = new_jobs(data, role["id"])
    if not jobs and not test:
        return None
    day, app = run_day(data.get("run") or {}), role_url(role)
    shown = jobs[:top_n]
    left = total(jobs) - total(shown)
    good = sum(j["roles"][role["id"]]["match"] for j in jobs)
    headline = f"{plural(total(jobs), 'new ' + role['label'] + ' job')} today" if jobs else f"No new {role['label']} jobs today"
    subject = ("[Test] " if test else "") + headline + (f" · ★ {plural(good, 'good match', 'good matches')}" if good else "") + f" · {day}"

    lines = [subject, ""]
    for i, j in enumerate(shown, 1):
        star = "★ " if j["roles"][role["id"]]["match"] else ""
        lines += [f"{i}. {star}{j['title']} — {j['company']}", "   " + " · ".join([meta_line(j), *flags(j)]), f"   Apply: {j['apply_url']}", ""]
    if left:
        lines.append(f"…and {left} more in the app.")
    text = "\n".join(lines + [f"Open the app to filter, save and track: {app}", "", FEE_TIP]) + "\n"

    more_row = (f'<tr><td style="padding:0 0 4px;font-size:14px;color:{C["muted"]};text-align:center">'
                f'…and {plural(left, "more job")} in the app.</td></tr>') if left else ""
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{esc(subject)}</title></head>
<body style="margin:0;padding:0;background:{C['bg']};font-family:{FONT};color:{C['text']}">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{C['bg']}">
    <tr><td align="center" style="padding:20px 12px">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px">
        <tr><td style="padding:0 0 14px">
          <div style="font-size:13px;color:{C['muted']}">{APP_NAME} · {esc(day)}{' · test' if test else ''}</div>
          <div style="font-size:22px;line-height:1.25;font-weight:700;margin:3px 0 5px">{esc(headline)}</div>
        </td></tr>
        {''.join(_email_card(j, role) for j in shown)}
        {more_row}
        <tr><td align="center" style="padding:10px 0 18px">
          <a href="{esc(app)}" style="display:inline-block;border:1px solid {C['accent']};color:{C['accent']};text-decoration:none;font-weight:600;font-size:14px;padding:10px 20px;border-radius:8px">Open the app to filter, save &amp; track</a>
        </td></tr>
        <tr><td style="font-size:12px;line-height:1.5;color:{C['muted']};text-align:center">{FEE_TIP}</td></tr>
      </table>
    </td></tr>
  </table>
</body></html>
"""
    return subject, text, body


def _addresses(value: str | None) -> list[str]:
    return [a.strip() for a in (value or "").split(",") if a.strip()]


def email_ready() -> bool:
    return bool((os.environ.get("SMTP_USER") or "").strip() and (os.environ.get("SMTP_PASSWORD") or "").strip())


def send_email(mail: tuple[str, str, str | None], to: list[str], bcc: list[str]) -> bool:
    """Each person gets their own copy, so friends don't see each other's address."""
    user = os.environ["SMTP_USER"].strip()
    password = os.environ["SMTP_PASSWORD"].replace(" ", "").strip()
    subject, text, body = mail
    host = os.environ.get("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT") or 465)
    ctx = ssl.create_default_context()
    everyone = list(dict.fromkeys(to + bcc))
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, context=ctx, timeout=30)
        else:
            server = smtplib.SMTP(host, port, timeout=30)
            server.starttls(context=ctx)
        with server:
            server.login(user, password)
            for address in everyone:
                msg = EmailMessage()
                msg["Subject"], msg["From"], msg["To"] = subject, formataddr((APP_NAME, user)), address
                msg["Date"], msg["Message-ID"] = formatdate(localtime=True), make_msgid(domain=user.rsplit("@", 1)[-1])
                msg.set_content(text)
                if body:
                    msg.add_alternative(body, subtype="html")
                server.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        print("Gmail refused the login — SMTP_PASSWORD must be an App Password (myaccount.google.com/apppasswords).")
        return False
    except (smtplib.SMTPException, OSError) as e:
        print(f"Could not send the email ({e.__class__.__name__}).")
        return False
    print(f"Email sent to {plural(len(everyone), 'recipient')}.")
    return True


# ------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preview", action="store_true", help="print the messages instead of sending")
    ap.add_argument("--only", choices=("telegram", "email"), help="use just this channel")
    ap.add_argument("--test", action="store_true", help="mark as a test; emails go only to the maintainer")
    ap.add_argument("--failure", metavar="TEXT", help="email a short failure alert to EMAIL_BCC instead of the alerts")
    args = ap.parse_args()
    load_env()
    bcc = _addresses(os.environ.get("EMAIL_BCC"))

    if args.failure is not None:
        reason = args.failure or "today's run failed"
        mail = (f"⚠ {APP_NAME}: {reason}", f"{APP_NAME}: {reason}.\nCheck GitHub → Actions for details.\n", None)
        if args.preview:
            print(f"{mail[0]}\n\n{mail[1]}")
        elif not email_ready() or not bcc:
            print("Email not set up — no failure alert sent. GitHub also emails you when a run fails.")
        else:
            return 0 if send_email(mail, [], bcc) else 1
        return 0

    data = load_json(JOBS_FILE, None)
    if not data:
        print("web/public/data/jobs.json not found — run scripts/fetch_jobs.py first.")
        return 1
    cfg = read_config(CONFIG_FILE)
    channels = [args.only] if args.only else ["telegram", "email"]
    results: list[bool | None] = []

    if "telegram" in channels:
        text = build_telegram(data, cfg.get("telegram_top_n", 8), args.test)
        if args.preview:
            print(f"===== Telegram ({len(text)} characters) =====\n{text}\n")
        else:
            results.append(send_telegram(text))

    if "email" in channels:
        if not args.preview and not email_ready():
            print("Email not set up (SMTP_USER / SMTP_PASSWORD) — skipped.")
        else:
            for role in data["roles"]:
                mail = build_email(data, role, cfg.get("email_top_n", 12), args.test)
                var = f"EMAIL_TO_{role['id'].upper()}"
                to = _addresses(os.environ.get(var))
                if mail is None:
                    print(f"{role['label']}: no new jobs, no email.")
                elif args.preview:
                    out = Path(tempfile.gettempdir()) / f"ece-jobs-email-{role['id']}.html"
                    out.write_text(mail[2], encoding="utf-8")
                    print(f"===== Email: {role['label']} =====\nSubject: {mail[0]}\nHTML saved to {out}\n")
                elif args.test:
                    results.append(send_email(mail, bcc or [os.environ["SMTP_USER"].strip()], []))
                elif to:
                    results.append(send_email(mail, to, bcc))
                else:
                    print(f"{var} is empty — no {role['label']} email.")

    if args.preview:
        return 0
    if False in results:
        return 1
    if True not in results and "telegram" in channels:
        print("Nothing was sent: set up Telegram (or email) first.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
