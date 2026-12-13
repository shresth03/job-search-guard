"""The job seeker's profile. Each visitor sets their own in the browser; it is sent with every request and never stored.

Everything the model writes is checked against this profile: a number that appears nowhere in it is rejected.
"""
from __future__ import annotations

import re

WORK_AUTH = {
    "citizen": "US citizen",
    "permanent": "Authorized to work in the US without sponsorship (for example a green card)",
    "student": "F-1 student on CPT/OPT; no sponsorship needed now",
    "sponsor": "Will need visa sponsorship",
}
JOB_TYPES = ("full_time", "internship", "either")

# A fictional person, used for the "try it with an example" button, the samples and the test set.
EXAMPLE = {
    "name": "Alex Rivera",
    "summary": "MS in Business Analytics, graduating May 2027",
    "start": "January 2027",
    "location": "Dallas, TX",
    "work_auth": "student",
    "job_type": "full_time",
    "target_titles": ["analyst", "analytics", "business", "data", "operations", "automation", "finance", "fp&a", "strategy", "supply chain", "logistics"],
    "exclude_titles": ["nurse", "patient", "clinical", "front desk", "election", "driver", "cashier", "teacher", "receptionist", "sales associate", "warehouse associate", "caregiver"],
    "max_years": 2,
    "languages": [],
    "open_to": ["TX", "Texas", "Remote"],
    "avoid": [],
    "skills": ["SQL", "Python", "Excel", "Power BI", "Tableau", "Power Automate"],
    "achievements": [
        "Retail operations intern, Lakeside Market (Summer 2026): built a Power BI dashboard that cut weekly reporting from 6 hours to 1 hour.",
        "Class project: Python demand forecast for 40 stores that improved forecast accuracy by 12%.",
    ],
    "never_say": [],
    "mention_auth": True,
}

_LIST_FIELDS = ("target_titles", "exclude_titles", "languages", "open_to", "avoid", "skills", "achievements", "never_say")
_MAX_ITEMS, _MAX_ITEM_CHARS, _MAX_TEXT = 30, 400, 200


def _clean(s, n=_MAX_TEXT) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def normalize(p: dict | None) -> dict:
    """Accept what the browser sends, with types and sizes forced into range. An empty profile is allowed."""
    p = p if isinstance(p, dict) else {}
    out = {
        "name": _clean(p.get("name"), 80),
        "summary": _clean(p.get("summary")),
        "start": _clean(p.get("start"), 60),
        "location": _clean(p.get("location"), 80),
        "work_auth": p.get("work_auth") if p.get("work_auth") in WORK_AUTH else "citizen",
        "job_type": p.get("job_type") if p.get("job_type") in JOB_TYPES else "either",
        "mention_auth": bool(p.get("mention_auth", False)),
    }
    try:
        y = p.get("max_years")
        out["max_years"] = None if y in (None, "") else max(0, min(30, int(y)))
    except (TypeError, ValueError):
        out["max_years"] = None
    for k in _LIST_FIELDS:
        v = p.get(k) or []
        if isinstance(v, str):
            v = re.split(r"\n" if k == "achievements" else r"[\n,]", v)
        out[k] = [x for x in (_clean(i, _MAX_ITEM_CHARS) for i in list(v)[:_MAX_ITEMS]) if x]
    return out


def auth_sentence(p: dict) -> str:
    return {
        "citizen": "I'm a US citizen.",
        "permanent": "I'm authorized to work in the US and don't need sponsorship.",
        "student": f"I'm on an F-1 visa and can work full-time on CPT/OPT{' from ' + p['start'] if p.get('start') else ''}; no sponsorship is needed.",
        "sponsor": "I will need visa sponsorship.",
    }[p["work_auth"]]


AUTH_WORDS = {"citizen": r"citizen", "permanent": r"authori[sz]ed|sponsorship", "student": r"\b(CPT|OPT|F-1)\b", "sponsor": r"sponsor"}

NUM = re.compile(r"\$?\d[\d,]*(\.\d+)?\s?(%|k|K)?")


def norm_num(tok: str) -> str:
    return tok.replace("$", "").replace(",", "").replace(" ", "").lower()


def approved_numbers(p: dict) -> set[str]:
    """Every number in the profile, plus small numbers any message may need (a 15-minute call, recent years)."""
    text = " ".join([p.get("summary", ""), p.get("start", ""), p.get("location", "")] + p.get("achievements", []) + p.get("skills", []))
    nums = {norm_num(m.group(0)) for m in NUM.finditer(text)}
    nums |= {str(i) for i in range(0, 21)} | {"30", "60"} | {str(y) for y in range(2024, 2031)}
    return nums


def facts_for_model(p: dict) -> str:
    lines = [f"Name: {p['name'] or 'the candidate'}"]
    if p["summary"]:
        lines.append(f"Background: {p['summary']}")
    lines.append(f"Work authorization: {WORK_AUTH[p['work_auth']]}")
    if p["start"]:
        lines.append(f"Can start: {p['start']}")
    if p["location"]:
        lines.append(f"Based in: {p['location']}")
    if p["skills"]:
        lines.append("Skills: " + ", ".join(p["skills"]))
    for a in p["achievements"]:
        lines.append(f"Achievement: {a}")
    return "\n".join(lines)
