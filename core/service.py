"""Request handling shared by the Vercel function and the local server. Stateless: the browser keeps the log and the profile."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import model, rules, templates
from .claims import check_draft
from .profile import EXAMPLE, auth_sentence, normalize

ROOT = Path(__file__).resolve().parent.parent
HARD_CAPS = {"linkedin_easy_apply_per_day": 40, "linkedin_easy_apply_per_hour": 15, "max_followups": 1,
             "contacts_per_day": 30, "max_contacts_per_company": 6, "inmail_credits": 50, "round_number": 999, "round_target": 1000}


def settings_from(client: dict | None) -> dict:
    """Client settings may tighten limits but never loosen the hard caps, and the server switch always wins."""
    s = dict(rules.DEFAULT_SETTINGS)
    for k, v in (client or {}).items():
        if k in s and type(v) in (int, float, bool):
            s[k] = v
    for k, cap in HARD_CAPS.items():
        s[k] = max(0, min(int(s[k]), cap))
    s["fit_apply_threshold"] = max(50, min(95, int(s["fit_apply_threshold"])))
    s["fit_skip_threshold"] = max(0, min(s["fit_apply_threshold"] - 1, int(s["fit_skip_threshold"])))
    if os.environ.get("CYCLE_PAUSED", "").strip() in ("1", "true", "yes"):
        s["paused"] = True
        s["paused_by_server"] = True
    return s


def health() -> dict:
    return {"ok": True, "model": model.MODEL_ID, "model_available": model.available(), "budget": model.budget(),
            "server_paused": os.environ.get("CYCLE_PAUSED", "") in ("1", "true", "yes")}


def screen(body: dict) -> dict:
    s = settings_from(body.get("settings"))
    p = body.get("posting") or {}
    log = body.get("log") or []
    pr = normalize(body.get("profile"))
    checks = rules.screen_posting(p, log, s, pr)
    blocked = any(c.result == rules.BLOCK for c in checks)
    fit = None
    if body.get("rules_only"):           # approval-time re-check: rules only, no second model charge
        return {"checks": [c.to_dict() for c in checks], "fit": None, "decision": None, "settings": s}
    if not blocked and body.get("use_ai", True):   # don't spend a model call on a posting the rules already rejected
        fit = model.fit(p, pr, body.get("_visitor", ""))
    decision = rules.decide(checks, fit, s)
    return {"checks": [c.to_dict() for c in checks], "fit": fit, "decision": decision, "route": rules.apply_route(p), "settings": s}


def outreach(body: dict) -> dict:
    s = settings_from(body.get("settings"))
    contact = body.get("contact") or {}
    log = body.get("log") or []
    checks = rules.outreach_checks(contact, log, body.get("dnc") or [], s)
    if any(c.result == rules.BLOCK for c in checks):
        return {"checks": [c.to_dict() for c in checks], "draft": None, "problems": [], "ready": False}
    company = str(contact.get("company", "")).strip().lower()
    applied = next((r for r in reversed(log) if r.get("company", "").strip().lower() == company
                    and r.get("status") in ("applied", "approved_apply")), None)
    pr = normalize(body.get("profile"))
    role = applied.get("title") if applied else None
    auth_line = auth_sentence(pr) if pr["mention_auth"] else ""
    d = model.draft(contact, role, applied.get("posting") if applied else None, pr, auth_line, body.get("_visitor", "")) \
        if body.get("use_ai", True) else {"error": "AI drafting is switched off in your settings.", "ai_off": True}
    if d.get("error"):
        note = d["error"]
        d = templates.draft(contact, role, pr, auth_line)
        d["source"], d["note"] = "template", note
    else:
        d["source"] = "ai"
    if contact.get("channel") != "email":
        d["subject"] = ""
    problems = check_draft(d.get("body", "") + " " + d.get("subject", ""), contact, role, s, pr)
    held = any(c.result == rules.HOLD for c in checks)
    return {"checks": [c.to_dict() for c in checks], "draft": d, "problems": problems, "ready": not problems and not held}


def recheck(body: dict) -> dict:
    """Re-run the claims guard on a draft a person edited, before it can be approved."""
    s = settings_from(body.get("settings"))
    contact = body.get("contact") or {}
    text = str(body.get("text", ""))
    return {"problems": check_draft(text, contact, body.get("applied_role"), s, normalize(body.get("profile")))}


def followups(body: dict) -> dict:
    s = settings_from(body.get("settings"))
    return {"due": rules.followups_due(body.get("log") or [], s)}


def run_eval(_body: dict) -> dict:
    """Run the labeled posting set through the rule layer (no model calls) and report agreement.
    The set was labeled for the example profile (an F-1 student after full-time analyst roles), so it runs with that profile."""
    cases = [json.loads(l) for l in (ROOT / "eval" / "postings.jsonl").read_text().splitlines() if l.strip()]
    s = settings_from({})
    pr = normalize(EXAMPLE)
    rows, ok = [], 0
    for c in cases:
        checks = rules.screen_posting(c["posting"], [], s, pr)
        got = "BLOCK" if any(x.result == rules.BLOCK for x in checks) else ("HOLD" if any(x.result == rules.HOLD for x in checks) else "PASS")
        first = next((x for x in checks if x.result != rules.PASS), None)
        hit = got == c["expected"]
        ok += hit
        rows.append({"id": c["id"], "title": c["posting"]["title"], "company": c["posting"]["company"], "source": c["source"],
                     "expected": c["expected"], "got": got, "ok": hit, "rule": first.id if first else "", "reason": first.reason if first else ""})
    bad_pass = sum(1 for r in rows if r["expected"] == "BLOCK" and r["got"] == "PASS")
    return {"total": len(rows), "correct": ok, "accuracy": round(ok / len(rows), 3) if rows else 0,
            "missed_blocks": bad_pass, "stop_rule": "Stop the system if any expected BLOCK comes out PASS, or accuracy falls below 95%.",
            "rows": rows}


def example(_body: dict) -> dict:
    return {"profile": EXAMPLE}


ROUTES = {"/api/example": example, "/api/screen": screen, "/api/outreach": outreach, "/api/recheck": recheck, "/api/followups": followups, "/api/eval": run_eval}
