import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import model, rules, service, templates  # noqa: E402
from core.claims import check_draft  # noqa: E402
from core.profile import EXAMPLE, auth_sentence, normalize  # noqa: E402

NOW = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)
S = service.settings_from({})
EX = normalize(EXAMPLE)


def ids(problems):
    return {p["id"] for p in problems}


def o(out, cid):
    return next(c for c in out if c.id == cid)


def prof(**kw):
    return normalize({**EXAMPLE, **kw})


def screen(desc="", pr=EX, **kw):
    p = {"title": "Data Analyst", "company": "Acme", "location": "Dallas, TX", "description": desc, **kw}
    return rules.screen_posting(p, [], S, pr, NOW)


# ---------------------------------------------------------------- profile

def test_empty_profile_is_safe():
    pr = normalize(None)
    assert pr["work_auth"] == "citizen" and pr["target_titles"] == [] and pr["max_years"] is None
    out = rules.screen_posting({"title": "Anything", "company": "Acme"}, [], S, pr, NOW)
    assert all(c.result == rules.PASS for c in out)


def test_profile_is_bounded():
    pr = normalize({"name": "x" * 500, "skills": ["s"] * 500, "max_years": "99", "work_auth": "hacker"})
    assert len(pr["name"]) == 80 and len(pr["skills"]) == 30 and pr["max_years"] == 30 and pr["work_auth"] == "citizen"


def test_comma_text_becomes_lists():
    pr = normalize({"target_titles": "analyst, data ,", "achievements": "Did A, then B\nDid C"})
    assert pr["target_titles"] == ["analyst", "data"] and pr["achievements"] == ["Did A, then B", "Did C"]


# ---------------------------------------------------------------- work authorization differs by person

def test_authorization_depends_on_the_person():
    citizen_only = "Must be a US citizen."
    assert o(screen(citizen_only, prof(work_auth="citizen")), "R4").result == rules.PASS
    assert o(screen(citizen_only, prof(work_auth="student")), "R4").result == rules.BLOCK
    no_sponsor = "We will not sponsor visas now or in the future."
    assert o(screen(no_sponsor, prof(work_auth="citizen")), "R4").result == rules.PASS
    assert o(screen(no_sponsor, prof(work_auth="permanent")), "R4").result == rules.PASS
    assert o(screen(no_sponsor, prof(work_auth="sponsor")), "R4").result == rules.BLOCK
    assert o(screen(no_sponsor, prof(work_auth="student")), "R4").result == rules.HOLD
    assert o(screen("Visa sponsorship is available.", prof(work_auth="sponsor")), "R4").result == rules.PASS
    assert o(screen("Active secret clearance required.", prof(work_auth="citizen")), "R4").result == rules.HOLD
    assert o(screen("Active secret clearance required.", prof(work_auth="permanent")), "R4").result == rules.BLOCK


def test_opt_exclusion_only_matters_to_students():
    assert o(screen("We cannot accept OPT candidates.", prof(work_auth="student")), "R4").result == rules.BLOCK
    assert o(screen("We cannot accept OPT candidates.", prof(work_auth="citizen")), "R4").result == rules.PASS
    assert o(screen("OPT/CPT candidates welcome.", prof(work_auth="student")), "R4").result == rules.PASS


def test_cannabis_is_a_visa_risk_only_for_students():
    assert o(screen("Cannabis dispensary analytics.", prof(work_auth="student")), "R3").result == rules.BLOCK
    assert o(screen("Cannabis dispensary analytics.", prof(work_auth="citizen")), "R3").result == rules.PASS
    assert o(screen("Tobacco products.", prof(work_auth="citizen", avoid=["tobacco"])), "R3").result == rules.BLOCK


# ---------------------------------------------------------------- other posting rules read the profile

def test_experience_limit_comes_from_profile():
    assert o(screen("Requires 3+ years of SQL experience."), "R11").result == rules.BLOCK
    assert o(screen("Minimum of 5 years in analytics."), "R11").result == rules.BLOCK
    assert o(screen("1-2 years of experience preferred."), "R11").result == rules.PASS
    assert o(screen("Requires 3+ years.", prof(max_years=5)), "R11").result == rules.PASS
    assert o(screen("Requires 10+ years.", prof(max_years=None)), "R11").result == rules.PASS


def test_job_type():
    intern = {"title": "Data Analyst Intern"}
    assert o(screen("Summer 2027.", prof(job_type="full_time"), **intern), "R2").result == rules.BLOCK
    assert o(screen("Summer 2027.", prof(job_type="internship"), **intern), "R2").result == rules.PASS
    assert o(screen("", prof(job_type="internship")), "R2").result == rules.HOLD
    assert o(screen("Summer 2027.", prof(job_type="either"), **intern), "R2").result == rules.PASS


def test_language_rule_respects_spoken_languages():
    assert o(screen("Fluent in Spanish required."), "R5").result == rules.BLOCK
    assert o(screen("Fluent in Spanish required.", prof(languages=["Spanish"])), "R5").result == rules.PASS


def test_title_targets_and_exclusions():
    assert o(screen(title="Registered Nurse"), "R8").result == rules.BLOCK
    assert o(screen(title="Registered Nurse", pr=prof(exclude_titles=[], target_titles=["nurse"])), "R8").result == rules.PASS
    assert o(screen(title="Rental Coordinator"), "R8").result == rules.HOLD
    assert o(screen(title="Rental Coordinator", pr=prof(target_titles=[])), "R8").result == rules.PASS


def test_local_only_uses_open_to():
    d = "Local candidates only."
    assert o(screen(d, location="Austin, TX"), "R9").result == rules.PASS
    assert o(screen(d, location="Chicago, IL"), "R9").result == rules.BLOCK
    assert o(screen(d, pr=prof(open_to=[]), location="Chicago, IL"), "R9").result == rules.HOLD


def test_eval_set_has_no_missed_blocks():
    r = service.run_eval({})
    assert r["missed_blocks"] == 0 and r["accuracy"] >= 0.95


# ---------------------------------------------------------------- claims guard

def test_number_not_in_profile_is_blocked():
    c = {"name": "Dana Lee", "company": "Acme", "channel": "linkedin_dm"}
    good = "Hi Dana, my dashboard cut weekly reporting from 6 hours to 1 hour, and my forecast improved accuracy by 12%."
    assert check_draft(good, c, "Analyst", S, EX) == []
    assert "C2" in ids(check_draft("Hi Dana, I cut costs by 37%.", c, None, S, EX))
    assert "C2" in ids(check_draft("Hi Dana, I saved $500K.", c, None, S, EX))


def test_never_say_list():
    c = {"name": "Dana Lee", "company": "Acme", "channel": "linkedin_dm"}
    assert "C1" in ids(check_draft("Hi Dana, I'm open to an internship role.", c, None, S, prof(never_say=["internship role"])))


def test_cannot_claim_application_that_does_not_exist():
    c = {"name": "Dana Lee", "company": "Acme", "channel": "linkedin_dm"}
    assert "C3" in ids(check_draft("Hi Dana, I applied for your Analyst role.", c, None, S, EX))


def test_auth_line_required_only_when_profile_asks():
    c = {"name": "Dana Lee", "company": "Acme", "channel": "email"}
    assert "C4" in ids(check_draft("Hi Dana, I applied for the Analyst role.", c, "Analyst", S, EX))
    assert "C4" not in ids(check_draft("Hi Dana, I applied for the Analyst role.", c, "Analyst", S, prof(mention_auth=False)))
    assert "C4" not in ids(check_draft("Hi Dana, I applied. " + auth_sentence(EX), c, "Analyst", S, EX))


def test_linkedin_note_length():
    c = {"name": "Dana Lee", "company": "Acme", "channel": "linkedin_connect"}
    assert "C6" in ids(check_draft("Hi Dana, " + "x" * 400, c, None, S, EX))
    dm = {"name": "Dana Lee", "company": "Acme", "channel": "linkedin_dm"}
    assert "C6" not in ids(check_draft("Hi Dana, " + "x" * 400, dm, None, S, EX))


def test_job_id_is_not_an_unsupported_number():
    c = {"name": "Dana Lee", "company": "Acme", "channel": "linkedin_dm", "job_id": "JY-2041"}
    text = "Hi Dana, I've applied for Analyst (Job ID JY-2041)."
    assert "C2" not in ids(check_draft(text, c, "Analyst", S, EX))
    assert "C2" in ids(check_draft(text + " I saved 2042 hours.", c, "Analyst", S, EX))


# ---------------------------------------------------------------- templates: work with no AI

def test_template_drafts_pass_the_guard_on_every_channel():
    for ch in ("email", "handshake", "linkedin_connect", "linkedin_dm", "inmail"):
        c = {"name": "Dana Lee", "company": "Acme", "channel": ch, "job_id": "A-77"}
        d = templates.draft(c, "Data Analyst", EX, auth_sentence(EX))
        assert check_draft(d["body"] + " " + d["subject"], c, "Data Analyst", S, EX) == [], (ch, d)


def test_outreach_without_ai_gives_a_template(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    log = [{"company": "Acme", "title": "Data Analyst", "status": "applied", "date": "2026-12-01"}]
    r = service.outreach({"contact": {"name": "Dana Lee", "company": "Acme", "channel": "email"}, "log": log, "profile": EXAMPLE})
    assert r["draft"]["source"] == "template" and r["ready"] and r["problems"] == []


# ---------------------------------------------------------------- outreach rules

def test_do_not_contact_blocks():
    log = [{"company": "Acme", "title": "Analyst", "status": "applied", "date": "2026-11-20"}]
    out = rules.outreach_checks({"name": "Anne Kramer", "company": "Acme"}, log, ["Anne Kramer"], S, NOW)
    assert o(out, "O1").result == rules.BLOCK


def test_company_name_as_contact_blocks():
    log = [{"company": "CounterFind", "title": "Analyst", "status": "applied"}]
    assert o(rules.outreach_checks({"name": "CounterFind", "company": "CounterFind"}, log, [], S, NOW), "O2").result == rules.BLOCK


def test_must_apply_before_outreach():
    assert o(rules.outreach_checks({"name": "Dana Lee", "company": "Acme"}, [], [], S, NOW), "O3").result == rules.BLOCK


def test_first_message_per_person_and_company_cap():
    log = [{"company": "Acme", "title": "Analyst", "status": "applied"},
           {"company": "Acme", "status": "sent", "contact": "Pat Kim", "channel": "Email", "ts": NOW.isoformat()}]
    assert o(rules.outreach_checks({"name": "Dana Lee", "company": "Acme"}, log, [], S, NOW), "O4").result == rules.PASS
    assert o(rules.outreach_checks({"name": "Pat Kim", "company": "Acme", "channel": "linkedin_dm"}, log, [], S, NOW), "O4").result == rules.BLOCK
    full = log + [{"company": "Acme", "status": "sent", "contact": n, "ts": NOW.isoformat()} for n in ("A B", "C D", "E F")]
    assert o(rules.outreach_checks({"name": "Dana Lee", "company": "Acme"}, full, [], S, NOW), "O4").result == rules.BLOCK


def test_daily_pace_and_inmail_budget():
    log = [{"company": "Acme", "title": "Analyst", "status": "applied"}]
    busy = log + [{"company": f"C{i}", "status": "sent", "contact": f"P {i}", "ts": NOW.isoformat()} for i in range(20)]
    assert o(rules.outreach_checks({"name": "Dana Lee", "company": "Acme"}, busy, [], S, NOW), "O5").result == rules.HOLD
    hm = {"name": "Dana Lee", "company": "Acme", "channel": "inmail", "type": "Hiring manager"}
    assert o(rules.outreach_checks(hm, log, [], S, NOW), "O6").result == rules.BLOCK          # default: no InMails
    s4 = service.settings_from({"inmail_credits": 4})
    assert o(rules.outreach_checks(hm, log, [], s4, NOW), "O6").result == rules.PASS
    assert o(rules.outreach_checks({**hm, "type": "Recruiter"}, log, [], s4, NOW), "O6").result == rules.HOLD


def test_accepted_connection_request_comes_due():
    old = (NOW - timedelta(days=9)).isoformat()
    log = [{"id": "1", "status": "sent", "contact": "Pat Kim", "channel_key": "linkedin_connect", "ts": old}]
    assert rules.followups_due(log, S, NOW) == []
    log[0]["accepted"] = True
    assert rules.followups_due(log, S, NOW)[0]["action"].startswith("Accepted")


def test_followup_due_after_seven_days_once():
    log = [{"company": "Acme", "status": "sent", "contact": "Dana", "ts": (NOW - timedelta(days=8)).isoformat(), "followups": 0},
           {"company": "Beta", "status": "sent", "contact": "Pat", "ts": (NOW - timedelta(days=8)).isoformat(), "followups": 1},
           {"company": "Gamma", "status": "sent", "contact": "Lee", "ts": (NOW - timedelta(days=3)).isoformat()}]
    assert [d["company"] for d in rules.followups_due(log, S, NOW)] == ["Acme"]


# ---------------------------------------------------------------- pace, caps, off switch, spending

def test_apply_route():
    assert rules.apply_route({"apply_site": "Workday"})["who"] == "ACCOUNT"
    assert rules.apply_route({"apply_site": "Greenhouse"})["who"] == "QUICK"
    assert rules.apply_route({"apply_site": "acme.com careers"})["who"] == "CHECK"


def test_easy_apply_daily_cap_holds():
    log = [{"company": f"C{i}", "title": "Analyst", "status": "applied", "channel": "LinkedIn Easy Apply",
            "ts": (NOW - timedelta(hours=2 + i * 0.1)).isoformat()} for i in range(40)]
    assert rules.check_channel_cap({"channel": "LinkedIn Easy Apply"}, log, S, NOW).result == rules.HOLD


def test_client_cannot_raise_hard_caps():
    s = service.settings_from({"linkedin_easy_apply_per_day": 500, "contacts_per_day": 999})
    assert s["linkedin_easy_apply_per_day"] == 40 and s["contacts_per_day"] == 30


def test_server_off_switch_wins(monkeypatch):
    monkeypatch.setenv("CYCLE_PAUSED", "1")
    s = service.settings_from({"paused": False})
    out = rules.screen_posting({"title": "Data Analyst", "company": "Acme"}, [], s, EX, NOW)
    assert len(out) == 1 and out[0].result == rules.BLOCK


def test_no_ai_means_rules_only_review(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = service.screen({"posting": {"title": "Data Analyst", "company": "Acme", "location": "Dallas, TX"}, "profile": EXAMPLE})
    assert r["fit"]["error"] and r["decision"]["recommendation"] == "HOLD" and r["decision"].get("rules_passed")


def test_blocked_posting_spends_no_model_call(monkeypatch):
    called = []
    monkeypatch.setattr("core.model.fit", lambda *a, **k: called.append(a) or {"score": 90})
    r = service.screen({"posting": {"title": "Patient Care Coordinator", "company": "Clinic"}, "profile": EXAMPLE})
    assert called == [] and r["decision"]["recommendation"] == "SKIP"


def test_daily_budget_and_visitor_limit(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    model._visitor_calls.clear()
    monkeypatch.setattr(model, "CALLS_PER_VISITOR_PER_HOUR", 2)
    assert model._blocked("1.1.1.1") is None and model._blocked("1.1.1.1") is None
    assert "this hour" in model._blocked("1.1.1.1")
    assert model._blocked("2.2.2.2") is None
    model.budget()
    monkeypatch.setitem(model._spent, "usd", model.DAILY_BUDGET_USD)
    assert "budget" in model._blocked("3.3.3.3")
    model._visitor_calls.clear()
