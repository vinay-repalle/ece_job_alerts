"""Quick checks for the matching rules (no network).  Run: python -m unittest discover tests"""
import os
import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from common import CONFIG_FILE, load_companies, load_profiles, now_utc, read_config   # noqa: E402
from fetch_jobs import dedupe, filter_jobs, merge_history, todays_queries             # noqa: E402
from filters import Rules                                                             # noqa: E402
from notify import build_telegram                                                    # noqa: E402
from sources import COMPANY_SITE, RawJob, fetch_jsearch, fetch_workday                # noqa: E402

PROFILES = load_profiles()
RULES = Rules(read_config(CONFIG_FILE), PROFILES, load_companies(PROFILES))
ECE = "VLSI semiconductor embedded electronics role. "


def job(title, desc=ECE, company="Qualcomm", loc="Bangalore, India", source="LinkedIn", url="https://x.example/1", **kw):
    return RawJob(title=title, company=company, location=loc, url=url, source=source,
                  posted_at=now_utc() - timedelta(hours=5), description=desc, **kw)


def run(*jobs):
    kept, dropped = filter_jobs(list(jobs), RULES, 3, now_utc(), False)
    return kept, dict(dropped)


class Roles(unittest.TestCase):
    def tiers(self, title):
        return RULES.roles(job(title))

    def test_main_roles(self):
        for t in ("Physical Design Engineer", "STA Engineer", "SoC Implementation Engineer", "PnR Engineer", "ASIC Backend Engineer"):
            self.assertEqual(self.tiers(t), {"pd": "main"}, t)
        for t in ("5G PHY Engineer", "Protocol Stack Developer", "Engineer - WLAN Firmware", "L2/L3 Developer", "RF Engineer", "O-RAN Test Engineer"):
            self.assertEqual(self.tiers(t), {"wireless": "main"}, t)

    def test_other_ece(self):
        self.assertEqual(self.tiers("Graduate Engineer Trainee"), {"pd": "other", "wireless": "other"})
        self.assertEqual(self.tiers("Embedded Software Engineer"), {"wireless": "other"})
        self.assertEqual(self.tiers("RTL Design Engineer"), {"pd": "other"})

    def test_not_for_freshers_or_ece(self):
        for t in ("Senior Physical Design Engineer", "Staff Engineer", "Engineer III", "5G Architect", "Physical Design Intern",
                  "Lead STA Engineer", "Software Test Engineer", "Sales Engineer", "HR Trainee", "VLSI Training"):
            self.assertEqual(self.tiers(t), {}, t)


    def test_missing_description(self):
        kept, _ = run(job("CPU Design Verification Engineer", "", "SiFive", source=COMPANY_SITE, company_lists=["semiconductor"]),
                      job("Verification Engineer", "", "Random Co"))
        self.assertEqual([k["company"] for k in kept], ["SiFive"])


class Experience(unittest.TestCase):
    def exp(self, desc, title="Physical Design Engineer"):
        return RULES.experience(title, desc)["min"]

    def test_wordings(self):
        for text, want in {
            "2-4 years of experience": 2, "3–5 years in semiconductor industry": 3, "3\u20115 years in semiconductor industry": 3,
            "5 or more years of ASIC experience": 5, "Years of experience: 5-10": 5, "Minimum of 0 years of experience": 0,
            "B.Tech with 3 years of embedded firmware development": 3, "Experience: 0 to 2 yrs": 0,
            "Bachelor's degree and 4+ years": 4, "Freshers can apply": 0, "Great team": None,
            "NVIDIA has been transforming computing for more than 25 years": None,
        }.items():
            self.assertEqual(self.exp(text), want, text)

    def test_trainee_title_wins(self):
        self.assertEqual(self.exp("Mentors have 10+ years of industry experience", "Graduate Engineer Trainee"), 0)

    def test_limit(self):
        kept, dropped = run(job("Physical Design Engineer", ECE + "0-2 years experience"), job("STA Engineer", ECE + "3+ years experience"))
        self.assertEqual([k["title"] for k in kept], ["Physical Design Engineer"])
        self.assertEqual(dropped, {"experience": 1})

    def test_batch(self):
        for text, wrong in {"2027 batch only": True, "2024/2025 passouts": True, "2025 and 2026 batch": False, "2024-2026 pass outs": False,
                            "B.Tech 2026 graduates": False, "Founded in 2025": False, "Batch 2023 to 2027": False}.items():
            self.assertEqual(RULES.wrong_batch("GET", text), wrong, text)


class Money(unittest.TestCase):
    def hidden(self, text, company="Some Startup", official=False):
        return RULES.asks_money(job("VLSI Fresher", text, company), official)

    def test_hidden(self):
        for t in ("Registration fee of Rs 500 applies.", "Refundable deposit required.", "Pay after placement!", "100% placement guarantee",
                  "Training fee: 15,000", "Candidates have to pay Rs. 2000", "VLSI course with placement assistance", "Security deposit ₹5000",
                  "We do not ask for a registration fee but a refundable deposit is needed", "One month salary as service charge",
                  "No cost EMI available", "New batches starting Monday"):
            self.assertTrue(self.hidden(t), t)
        self.assertTrue(self.hidden("Great job", company="ABC VLSI Academy"))

    def test_shown(self):
        for t in ("We never charge any registration fee.", "Beware of fraud: nobody should pay a security deposit.",
                  "Paid training for 3 months, then full-time job.", "Design for coffee machines", "Free training provided with a confirmed job"):
            self.assertFalse(self.hidden(t), t)

    def test_training_institutes_are_hidden(self):
        for company, text in (("vlsimonks design pvt ltd.", ECE), ("New Co", "New Co is a leading VLSI training institute."),
                              ("New Co", "Committed to supporting education for students interested in VLSI."), ("New Co", "We have trained 5,000+ students.")):
            self.assertTrue(self.hidden(text, company), text)
        for text in ("We are not a training institute.", "We provide free training to freshers, then a full-time job.", "Visit our training center."):
            self.assertFalse(self.hidden(text), text)
        self.assertFalse(self.hidden("Education for students is one of our markets.", "Qualcomm"))

    def test_bond(self):
        for t in ("Salary : Rs.15,000 to 22,000, Bond : 2 - Years", "2 years bond", "Service bond applicable", "Must sign a 2-year bond",
                  "Two year service agreement", "18 months service commitment", "Bond of 1.5 years"):
            self.assertTrue(RULES.has_bond(t), t)
        for t in ("No bond", "There is no service bond.", "Experience with wire bond and bond pads", "3 years wire bond experience",
                  "2 years bond pad design", "Service level agreement", "Bond wire of 25 um"):
            self.assertFalse(RULES.has_bond(t), t)

    def test_saved_jobs_are_rechecked(self):
        kept, _ = run(job("VLSI Engineer", ECE + "Bond : 2 - Years", "New Chip Co"))
        old = {k: v for k, v in kept[0].items() if k != "bond"}
        self.assertTrue(RULES.recheck(old) and old["bond"])
        self.assertFalse(RULES.recheck({**old, "company": "VLSIMONKS"}))

    def test_training_job_is_marked(self):
        kept, _ = run(job("VLSI Fresher Engineer", ECE + "Freshers. Free training and a confirmed job offer.", "New Chip Co"))
        self.assertTrue(kept[0]["training"])


class TrustAndRank(unittest.TestCase):
    def test_trusted_names(self):
        for n in ("Intel Technology India Pvt Ltd", "Tessolve Semiconductor", "MediaTek Bangalore", "Samsung R&D Institute India", "NXP Semiconductors"):
            self.assertTrue(RULES.is_trusted_company(n), n)
        for n in ("Intelligent Staffing", "Armada HR", "Unknown Labs", "Applejack Consultancy", ""):
            self.assertFalse(RULES.is_trusted_company(n), n)

    def test_order(self):
        kept, _ = run(job("Physical Design Engineer", ECE + "ICC2 PrimeTime STA CTS. Freshers.", "Nobody Knows Us"),
                      job("Physical Design Engineer", ECE + "ICC2 PrimeTime STA CTS. Freshers.", "Intel"),
                      job("DFT Engineer", ECE + "Freshers.", "Intel"),
                      job("Physical Design Engineer", ECE + "ICC2 PrimeTime STA CTS. Freshers.", "AMD", "Pune, India"))
        order = sorted(kept, key=lambda k: -k["roles"]["pd"]["score"])
        self.assertEqual([(k["company"], k["trust"]) for k in order],
                         [("Intel", "trusted"), ("AMD", "trusted"), ("Nobody Knows Us", "verify"), ("Intel", "trusted")])
        self.assertEqual([k["roles"]["pd"]["match"] for k in order], [True, True, False, False])

    def test_cities(self):
        kept, dropped = run(job("STA Engineer", loc="Noida, India"), job("STA Engineer", loc="Hyderabad, Telangāna, India"),
                            job("5G Engineer", loc="India", is_remote=True), job("STA Engineer", loc="India", is_remote=True))
        self.assertEqual([k["location"] for k in kept], ["Hyderabad", "Remote (India)"])
        self.assertEqual(dropped, {"location": 2})


class Merging(unittest.TestCase):
    def recs(self, *jobs):
        return dedupe(run(*jobs)[0])

    def test_same_title_different_openings_stay_separate(self):
        a = job("Engineer", source=COMPANY_SITE, url="https://c.example/job/1", company="Tejas Networks")
        b = job("Engineer", source=COMPANY_SITE, url="https://c.example/job/2", company="Tejas Networks")
        self.assertEqual(len(self.recs(a, b)), 2)

    def test_board_copy_joins_company_page(self):
        board = job("STA Engineer", company="Qualcomm India Pvt Ltd")
        page = job("STA Engineer", source=COMPANY_SITE, url="https://c.example/job/9")
        merged = list(self.recs(board, page).values())
        self.assertEqual(len(merged), 1)
        self.assertEqual((merged[0]["trust"], len(merged[0]["links"])), ("company", 2))

        history = {}
        merge_history(history, self.recs(board), "2026-12-20")
        merge_history(history, self.recs(page), "2026-12-21")
        merge_history(history, self.recs(board), "2026-12-22")
        self.assertEqual([(j["trust"], j["first_seen"]) for j in history.values()], [("company", "2026-12-20")])


class Queries(unittest.TestCase):
    def test_two_per_role_and_rotation(self):
        day1, day2 = todays_queries(PROFILES, 2, 100), todays_queries(PROFILES, 2, 101)
        self.assertEqual(len(day1), 4)
        self.assertFalse(set(day1) & set(day2))
        self.assertEqual(len(todays_queries(PROFILES, 1, 100)), 2)


class FakeReply:
    def __init__(self, status, body=None):
        self.status_code, self.ok, self.headers, self._body = status, status < 400, {"X-RateLimit-Requests-Remaining": "7"}, body

    def json(self):
        return self._body


class Sources(unittest.TestCase):
    def test_workday_uses_the_sites_country_filter(self):
        calls = []

        class Client:
            def call(self, method, url, **kw):
                calls.append(kw["json"])
                posts = [{"title": f"J{len(calls)}-{i}", "externalPath": f"/job/{len(calls)}-{i}", "postedOn": "Posted Yesterday"} for i in range(20)]
                return {"total": 90, "jobPostings": posts, "facets": [{"facetParameter": "timeType", "values": [{"descriptor": "Full time", "id": "f"}]},
                        {"facetParameter": "locationMainGroup", "values": [{"facetParameter": "Country", "values": [{"descriptor": "India", "id": "in1"}]}]}]}

        jobs = fetch_workday({"name": "X", "tenant": "x", "wd": "wd1", "site": "S"}, 2, Client(), now_utc(), 7)
        self.assertEqual([c["appliedFacets"] for c in calls], [{}, {"Country": ["in1"]}, {"Country": ["in1"]}])
        self.assertEqual([c["offset"] for c in calls], [0, 0, 20])
        self.assertEqual(len(jobs), 40)

    def test_jsearch_stops_when_quota_is_used_up(self):
        class Session:
            calls = 0

            def get(self, *a, **kw):
                Session.calls += 1
                return FakeReply(429)

        jobs, left, errors = fetch_jsearch(["a", "b", "c"], "3days", "key", Session())
        self.assertEqual((jobs, left, len(errors), Session.calls), ([], 7, 1, 1))


class Telegram(unittest.TestCase):
    def test_one_message_fits_with_a_section_per_role(self):
        os.environ["GITHUB_REPOSITORY"] = "someone/ece"
        recs = list(dedupe(run(*[job(f"Physical Design Engineer {c}" * 3, ECE + "Freshers", source=COMPANY_SITE, url=f"https://c.example/{c}?a=1&b=<2>")
                                 for c in "abcdefghijklmnop"])[0]).values())
        data = {"run": {"date": "2026-12-23", "new_ids": [r["id"] for r in recs]}, "jobs": recs,
                "roles": [{"id": p["id"], "label": p["label"], "emoji": p["emoji"]} for p in PROFILES]}
        text = build_telegram(data, 16)
        self.assertLess(len(text), 4096)
        self.assertIn("<b>Physical Design</b> · 16 new", text)
        self.assertIn("<b>5G / Wireless</b>\nNo new jobs today.", text)
        self.assertNotIn("<2>", text)


if __name__ == "__main__":
    unittest.main()
