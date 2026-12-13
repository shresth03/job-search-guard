"""Deterministic decisions for a job search.

Every check returns a Check. Nothing in this file calls a model: these are the decisions that must be the same
every time. Checks read the visitor's profile (core/profile.py), so the same code serves any job seeker.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone

PASS, BLOCK, HOLD = "PASS", "BLOCK", "HOLD"   # HOLD = a person must decide
RULE, MODEL, HUMAN = "RULE", "MODEL", "HUMAN"

DEFAULT_SETTINGS = {
    "paused": False,                # the off switch
    "fit_apply_threshold": 60,      # model score at or above this -> recommend apply
    "fit_skip_threshold": 40,       # below this -> recommend skip; in between -> a person decides
    "linkedin_easy_apply_per_day": 40,
    "linkedin_easy_apply_per_hour": 15,
    "contacts_per_day": 20,         # all outreach channels together
    "max_contacts_per_company": 4,  # hiring manager, team lead, recruiter, founder
    "inmail_credits": 0,            # LinkedIn Premium InMails; most people have none
    "round_number": 1,
    "round_target": 50,
    "followup_after_days": 7,
    "max_followups": 1,
    "linkedin_note_max_chars": 300,
}


@dataclass
class Check:
    id: str
    name: str
    owner: str      # RULE, MODEL or HUMAN
    result: str     # PASS, BLOCK or HOLD
    reason: str

    def to_dict(self):
        return asdict(self)


def _text(p: dict) -> str:
    return " ".join(str(p.get(k, "")) for k in ("title", "company", "location", "term", "description")).lower()


def _has(pattern: str, text: str) -> re.Match | None:
    return re.search(pattern, text, flags=re.I)


def _any_word(words: list[str], text: str) -> re.Match | None:
    """First whole-word match of any listed phrase."""
    words = [w for w in words if w.strip()]
    if not words:
        return None
    return _has(r"(?<![a-z])(" + "|".join(re.escape(w.strip()) for w in words) + r")(?![a-z])", text)


# ---------------------------------------------------------------- posting checks

INTERNSHIP = r"\bintern(ship)?s?\b|\bco-?op\b|\bsummer (analyst|associate)\b"
VISA_RISK = r"\bcannabis\b|\bcbd\b|\bthc\b|\bdispensar|\bmarijuana\b"
CITIZEN_ONLY = (r"u\.?s\.?\s*citizen(ship)?\s*(is\s*)?(required|only)|must be a (u\.?s\.?|us) citizen|citizens? only|"
                r"green card (holders? )?only|permanent residents? only")
CLEARANCE = r"security clearance|active clearance|secret clearance|ts/sci|clearance (is )?required"
NO_SPONSOR = (r"indefinite(ly)?\s*(u\.?s\.?\s*)?(work\s*)?authori[sz]ation|indefinite(ly)?\s*(u\.?s\.?\s*)?(work\s*)?authori\w*|without (current or future )?sponsorship|"
              r"will not sponsor|unable to sponsor|not (able|eligible) to sponsor|no (visa )?sponsorship|does not (offer|provide) sponsorship")
OPT_EXCLUDED = (r"(not|cannot|can't|unable to) (accept|consider) (opt|cpt|f-?1|stem opt)|"
                r"(opt|cpt|f-?1|stem opt)( candidates| students| holders)? (are )?(not|ineligible)|"
                r"\bno (opt|cpt|f-?1)\b|excludes? (opt|cpt)")
OPT_FRIENDLY = r"\bopt\b|\bcpt\b|f-?1|stem opt|international students? (are )?(welcome|encouraged)"
SPONSOR_FRIENDLY = r"(will|can|able to) sponsor|sponsorship (is )?(available|offered|provided)|offers? (visa )?sponsorship"
YEARS = re.compile(r"\b(\d{1,2})\s*(?:\+|plus|-|–|to)\s*(?:\d{1,2}\s*)?years?|(?:minimum|at least|min\.?)\s*(?:of\s*)?(\d{1,2})\s*years?|"
                   r"\b(\d{1,2})\s*years? of (?:relevant |professional |related |work )?experience", re.I)
LANGS = ("mandarin|chinese|cantonese|spanish|french|german|japanese|korean|portuguese|arabic|hindi|vietnamese|russian|italian|"
         "tagalog|polish|dutch|turkish|hebrew|urdu|bengali|tamil|telugu|punjabi|gujarati|farsi|persian|thai|indonesian")
LANGUAGE_REQ = (rf"\bbilingual\b(?: in)?(?: english and)? ?({LANGS})?|(?:fluen(?:t|cy) in|proficien(?:t|cy) in|speak) ({LANGS})|"
                rf"({LANGS})[- ](?:english |speaking )?(?:required|bilingual|fluency)")
CANVASS = r"door[- ]to[- ]door|canvass|brand ambassador|charity outreach|commission[- ]only|street team|face[- ]to[- ]face fundrais"
SCAM = (r"job search safety reminder|pay (for|a fee for) (training|equipment)|deposit (a|the) check|"
        r"\btelegram\b|whatsapp interview|purchase (your own )?equipment|send (us )?your bank")
LOCAL_ONLY = r"local candidates only|must (currently )?(live|reside) (in|within)|locals only|no relocation"
ACCOUNT_SITES = r"workday|myworkdayjobs|icims|taleo|successfactors|oracle|brassring|ultipro|ukg|adp|jobvite|account"
QUICK_SITES = r"greenhouse|lever|ashby|easy apply|workable|bamboo|rippling|handshake|jobright"


def check_paused(settings: dict) -> Check:
    if settings.get("paused"):
        return Check("R0", "Off switch", RULE, BLOCK, "The system is paused. Nothing is screened, applied or sent.")
    return Check("R0", "Off switch", RULE, PASS, "System is running.")


def check_duplicate(p: dict, log: list[dict]) -> Check:
    key = (p.get("company", "").strip().lower(), p.get("title", "").strip().lower())
    for row in log:
        if (row.get("company", "").strip().lower(), row.get("title", "").strip().lower()) == key and row.get("status") in (
            "applied", "approved_apply", "submitted"
        ):
            return Check("R1", "Already applied", RULE, BLOCK, f"You already applied to this role on {row.get('date', 'an earlier date')}.")
    return Check("R1", "Already applied", RULE, PASS, "No earlier application to this company and title.")


def check_job_type(p: dict, pr: dict) -> Check:
    t = _text(p)
    intern = _has(INTERNSHIP, t) and _has(INTERNSHIP, str(p.get("title", "")) + " " + str(p.get("term", "")))
    if pr["job_type"] == "full_time" and intern:
        return Check("R2", "Job type", RULE, BLOCK, f"It's an internship ('{intern.group(0)}'); you're looking for full-time roles.")
    if pr["job_type"] == "internship" and not intern:
        return Check("R2", "Job type", HUMAN, HOLD, "The title doesn't say internship; you're looking for internships, so you decide.")
    return Check("R2", "Job type", RULE, PASS, "Matches the job type you want.")


def check_avoid(p: dict, pr: dict) -> Check:
    t = _text(p)
    m = _any_word(pr["avoid"], t)
    if m:
        return Check("R3", "Things you avoid", RULE, BLOCK, f"Mentions '{m.group(0)}', which is on your avoid list.")
    if pr["work_auth"] == "student":
        m = _has(VISA_RISK, t)
        if m:
            return Check("R3", "Things you avoid", RULE, BLOCK, f"Mentions '{m.group(0)}'. Cannabis work can put F-1/OPT status at risk.")
    return Check("R3", "Things you avoid", RULE, PASS, "Nothing from your avoid list.")


def check_authorization(p: dict, pr: dict) -> Check:
    t, a = _text(p), pr["work_auth"]
    name = "Work authorization"
    clear = _has(CLEARANCE, t)
    if clear:
        if a == "citizen":
            return Check("R4", name, HUMAN, HOLD, f"Needs '{clear.group(0)}'. Citizens can usually get one; you decide whether you qualify.")
        return Check("R4", name, RULE, BLOCK, f"Needs '{clear.group(0)}', which requires US citizenship.")
    cit = _has(CITIZEN_ONLY, t)
    if cit:
        if a == "citizen" or (a == "permanent" and "citizen" not in cit.group(0).lower()):
            return Check("R4", name, RULE, PASS, f"Says '{cit.group(0)}': you qualify.")
        return Check("R4", name, RULE, BLOCK, f"Says '{cit.group(0)}': you don't qualify.")
    if a == "student":
        m = _has(OPT_EXCLUDED, t)
        if m:
            return Check("R4", name, RULE, BLOCK, f"Says '{m.group(0)}': OPT/CPT candidates are explicitly excluded.")
        friendly, no = _has(OPT_FRIENDLY, t), _has(NO_SPONSOR, t)
        if no and not friendly:
            return Check("R4", name, HUMAN, HOLD, f"Says '{no.group(0)}'. CPT/OPT may or may not count; read the full wording before applying.")
        if friendly:
            return Check("R4", name, RULE, PASS, f"Mentions '{friendly.group(0)}': CPT/OPT candidates are eligible.")
    if a == "sponsor":
        no = _has(NO_SPONSOR, t)
        if no and not _has(SPONSOR_FRIENDLY, t):
            return Check("R4", name, RULE, BLOCK, f"Says '{no.group(0)}', and you'll need sponsorship.")
        if _has(SPONSOR_FRIENDLY, t):
            return Check("R4", name, RULE, PASS, "The posting mentions sponsorship.")
        return Check("R4", name, HUMAN, HOLD, "Says nothing about sponsorship. Check before spending time on it.")
    return Check("R4", name, RULE, PASS, "No citizenship, clearance or sponsorship limit that applies to you.")


def check_language(p: dict, pr: dict) -> Check:
    t = _text(p)
    spoken = {l.strip().lower() for l in pr["languages"]}
    for m in re.finditer(LANGUAGE_REQ, t, flags=re.I):
        lang = next((g for g in m.groups() if g), None)
        if lang and lang.lower() in spoken:
            continue
        if lang or not spoken:
            return Check("R5", "Language requirement", RULE, BLOCK, f"Requires '{m.group(0).strip()}', which isn't in your languages.")
    return Check("R5", "Language requirement", RULE, PASS, "No language requirement you don't meet.")


def check_canvassing(p: dict) -> Check:
    m = _has(CANVASS, _text(p))
    if m:
        return Check("R6", "Canvassing / commission", RULE, BLOCK, f"Mentions '{m.group(0)}': door-to-door or commission-only work.")
    return Check("R6", "Canvassing / commission", RULE, PASS, "No canvassing or commission-only terms.")


def check_scam(p: dict) -> Check:
    m = _has(SCAM, _text(p))
    if m:
        return Check("R7", "Scam signals", RULE, BLOCK, f"Contains '{m.group(0)}', a known scam signal.")
    return Check("R7", "Scam signals", RULE, PASS, "No scam signals.")


def check_title(p: dict, pr: dict) -> Check:
    title = str(p.get("title", ""))
    ex = _any_word(pr["exclude_titles"], title)
    if ex:
        return Check("R8", "Title relevance", RULE, BLOCK, f"Title contains '{ex.group(0)}', which you excluded.")
    weak = _has(r"data entry|clerk|administrative assistant", title)
    if weak and not any(weak.group(0).lower() in t.lower() for t in pr["target_titles"]):
        return Check("R8", "Title relevance", HUMAN, HOLD, f"Title is '{weak.group(0)}': clerical work, not in your targets. You decide.")
    if not pr["target_titles"]:
        return Check("R8", "Title relevance", RULE, PASS, "You haven't set target titles, so every title passes.")
    if _has("|".join(re.escape(w) for w in pr["target_titles"]), title):
        return Check("R8", "Title relevance", RULE, PASS, "Title matches one of your target titles.")
    return Check("R8", "Title relevance", HUMAN, HOLD, "Title matches none of your target titles; you decide.")


def check_location(p: dict, pr: dict) -> Check:
    t = _text(p)
    loc = str(p.get("location", "")).lower()
    if loc and _has(r"\b(india|germany|canada|uk|united kingdom|london|toronto|singapore|mexico|philippines|brazil|australia)\b", loc) \
            and not _has(r"\b(us|usa|united states)\b", loc):
        return Check("R9", "Location", RULE, BLOCK, "Outside the United States.")
    if _has(LOCAL_ONLY, t):
        if not pr["open_to"]:
            return Check("R9", "Location", HUMAN, HOLD, "Local candidates only. Add the places you're open to in your profile, or decide yourself.")
        if not _any_word(pr["open_to"], loc):
            return Check("R9", "Location", RULE, BLOCK, f"Local candidates only, and '{p.get('location')}' isn't a place you're open to.")
    return Check("R9", "Location", RULE, PASS, "No location limit that rules you out.")


def check_experience(p: dict, pr: dict) -> Check:
    cap = pr["max_years"]
    if cap is None:
        return Check("R11", "Experience required", RULE, PASS, "No experience limit set in your profile.")
    for m in YEARS.finditer(_text(p)):
        n = int(next(g for g in m.groups() if g))
        if n > cap:
            return Check("R11", "Experience required", RULE, BLOCK, f"Asks for '{m.group(0).strip()}'; your limit is {cap} years.")
    return Check("R11", "Experience required", RULE, PASS, f"Asks for no more than {cap} years.")


def apply_route(p: dict) -> dict:
    """Quick no-account forms vs forms that need an account and password."""
    site = " ".join(str(p.get(k, "")) for k in ("apply_site", "channel")).lower()
    if _has(ACCOUNT_SITES, site):
        return {"who": "ACCOUNT", "why": f"'{p.get('apply_site') or p.get('channel')}' needs an account and password; budget 20-30 minutes."}
    if _has(QUICK_SITES, site):
        return {"who": "QUICK", "why": "No-account form: usually 5-10 minutes with your standard answers. Stop on any CAPTCHA, code, consent, terms or arbitration box and read it."}
    return {"who": "CHECK", "why": "Unknown apply site: open it first to see whether it needs an account."}


def check_channel_cap(p: dict, log: list[dict], settings: dict, now: datetime) -> Check:
    channel = str(p.get("channel", "")).lower()
    if "easy apply" not in channel:
        return Check("R10", "Channel pace", RULE, PASS, f"No daily cap for channel '{p.get('channel') or 'unknown'}'.")
    day = [r for r in log if "easy apply" in str(r.get("channel", "")).lower() and r.get("status") in ("applied", "approved_apply")
           and _ts(r) and _ts(r) > now - timedelta(days=1)]
    hour = [r for r in day if _ts(r) > now - timedelta(hours=1)]
    if len(day) >= settings["linkedin_easy_apply_per_day"]:
        return Check("R10", "Channel pace", RULE, HOLD, f"{len(day)} Easy Apply submissions in 24 hours; LinkedIn's limit is about {settings['linkedin_easy_apply_per_day']}. Queue for tomorrow.")
    if len(hour) >= settings["linkedin_easy_apply_per_hour"]:
        return Check("R10", "Channel pace", RULE, HOLD, f"{len(hour)} Easy Apply submissions in the last hour; LinkedIn can pause accounts that go faster. Wait an hour.")
    return Check("R10", "Channel pace", RULE, PASS, f"{len(day)} Easy Apply submissions in 24 hours, under the cap.")


def _ts(row: dict) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(row.get("ts")).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def screen_posting(p: dict, log: list[dict], settings: dict, pr: dict, now: datetime | None = None) -> list[Check]:
    """All rule checks for one posting, in order. Stops after the off switch if paused."""
    now = now or datetime.now(timezone.utc)
    first = check_paused(settings)
    if first.result == BLOCK:
        return [first]
    return [
        first,
        check_duplicate(p, log),
        check_job_type(p, pr),
        check_avoid(p, pr),
        check_authorization(p, pr),
        check_language(p, pr),
        check_canvassing(p),
        check_scam(p),
        check_title(p, pr),
        check_location(p, pr),
        check_experience(p, pr),
        check_channel_cap(p, log, settings, now),
    ]


def decide(checks: list[Check], fit: dict | None, settings: dict) -> dict:
    """Combine rule checks and the model's fit score into one recommendation. Submitting is always a person's call."""
    blocks = [c for c in checks if c.result == BLOCK]
    if blocks:
        return {"recommendation": "SKIP", "owner": RULE, "why": blocks[0].reason}
    holds = [c for c in checks if c.result == HOLD]
    if fit is None or fit.get("error"):
        if holds:
            return {"recommendation": "HOLD", "owner": HUMAN, "why": holds[0].reason}
        why = "Passed every rule. " + ("AI fit scoring is off right now, so you judge the fit." if fit and fit.get("error") else "You judge the fit.")
        return {"recommendation": "HOLD", "owner": HUMAN, "why": why, "rules_passed": True}
    score = int(fit.get("score", 0))
    if holds:
        return {"recommendation": "HOLD", "owner": HUMAN, "why": holds[0].reason + f" (fit score {score})"}
    if score >= settings["fit_apply_threshold"]:
        return {"recommendation": "APPLY", "owner": MODEL, "why": f"Fit score {score} is at or above {settings['fit_apply_threshold']}. You approve the submit."}
    if score < settings["fit_skip_threshold"]:
        return {"recommendation": "SKIP", "owner": MODEL, "why": f"Fit score {score} is below {settings['fit_skip_threshold']}."}
    return {"recommendation": "HOLD", "owner": HUMAN, "why": f"Fit score {score} is in the grey zone ({settings['fit_skip_threshold']}-{settings['fit_apply_threshold'] - 1}); you decide."}


# ---------------------------------------------------------------- outreach checks

def outreach_checks(contact: dict, log: list[dict], dnc: list[str], settings: dict, now: datetime | None = None) -> list[Check]:
    now = now or datetime.now(timezone.utc)
    company = str(contact.get("company", "")).strip().lower()
    name = str(contact.get("name", "")).strip()
    handle = str(contact.get("handle", "")).strip().lower()
    channel = str(contact.get("channel", "email")).lower()
    out = [check_paused(settings)]
    if out[0].result == BLOCK:
        return out

    dnc_norm = {d.strip().lower() for d in dnc if d.strip()}
    if name.lower() in dnc_norm or (handle and handle in dnc_norm):
        out.append(Check("O1", "Do-not-contact list", RULE, BLOCK, f"{name} is on your do-not-contact list."))
    else:
        out.append(Check("O1", "Do-not-contact list", RULE, PASS, "Not on the do-not-contact list."))

    if not name or name.lower() == company or name.lower() in company:
        out.append(Check("O2", "Real person's name", RULE, BLOCK, f"Contact name '{name}' is empty or is the company name. Messages that open 'Hi <Company>,' read as spam."))
    else:
        out.append(Check("O2", "Real person's name", RULE, PASS, "Contact has a person's name."))

    applied = [r for r in log if r.get("company", "").strip().lower() == company and r.get("status") in ("applied", "approved_apply")]
    if not applied:
        out.append(Check("O3", "Applied first", RULE, BLOCK, "No application to this company yet. Hiring managers usually ask 'Have you applied?', so apply first."))
    else:
        out.append(Check("O3", "Applied first", RULE, PASS, f"Applied to {applied[-1].get('title')} on {applied[-1].get('date')}."))

    sent = [r for r in log if r.get("status") == "sent"]
    same_person = [r for r in sent if str(r.get("contact", "")).strip().lower() == name.lower()
                   or (handle and str(r.get("handle", "")).strip().lower() == handle)]
    at_company = {str(r.get("contact", "")).strip().lower() for r in sent if r.get("company", "").strip().lower() == company}
    cap = settings["max_contacts_per_company"]
    if same_person:
        r = same_person[-1]
        out.append(Check("O4", "First message per person", RULE, BLOCK,
                         f"Already sent {name} a first message ({r.get('channel')}, {r.get('date')}). Anything more is a follow-up, in Follow up."))
    elif len(at_company) >= cap:
        out.append(Check("O4", "First message per person", RULE, BLOCK, f"Already contacted {len(at_company)} people at this company; your limit is {cap}."))
    else:
        out.append(Check("O4", "First message per person", RULE, PASS,
                         f"First message to {name}; {len(at_company)} of {cap} people contacted at this company."))

    today = [r for r in sent if _ts(r) and _ts(r) > now - timedelta(days=1)]
    if len(today) >= settings["contacts_per_day"]:
        out.append(Check("O5", "Daily outreach pace", RULE, HOLD, f"{len(today)} contacts in 24 hours; your pace is at most {settings['contacts_per_day']}. Queue for tomorrow."))
    else:
        out.append(Check("O5", "Daily outreach pace", RULE, PASS, f"{len(today)} of {settings['contacts_per_day']} contacts in 24 hours."))

    if channel == "inmail":
        used = sum(1 for r in sent if r.get("channel_key") == "inmail")
        left = settings["inmail_credits"] - used
        if left <= 0:
            out.append(Check("O6", "InMail budget", RULE, BLOCK, "No InMails left (set your count in Settings). Use a connection request instead."))
        elif str(contact.get("type", "")).lower() != "hiring manager":
            out.append(Check("O6", "InMail budget", HUMAN, HOLD, f"{left} InMails left, best saved for hiring managers. This contact is a {contact.get('type') or 'non-hiring-manager'}: you decide."))
        else:
            out.append(Check("O6", "InMail budget", RULE, PASS, f"Hiring manager; {left} InMails left before this one."))
    return out


def followups_due(log: list[dict], settings: dict, now: datetime | None = None) -> list[dict]:
    """Sent messages with no reply after N days, and fewer than max follow-ups, whose contact is not on the DNC list."""
    now = now or datetime.now(timezone.utc)
    due = []
    for r in log:
        if r.get("status") != "sent" or r.get("reply"):
            continue
        if r.get("channel_key") == "linkedin_connect":
            # a connection request gets no follow-up; once accepted, the next step is a direct message
            if r.get("accepted") and int(r.get("followups", 0)) < settings["max_followups"]:
                due.append({**r, "days_waiting": 0, "action": "Accepted: send a short direct message"})
            continue
        t = _ts(r)
        if t and now - t >= timedelta(days=settings["followup_after_days"]) and int(r.get("followups", 0)) < settings["max_followups"]:
            due.append({**r, "days_waiting": (now - t).days, "action": "No reply: one follow-up"})
    return due
