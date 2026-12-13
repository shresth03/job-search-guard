"""Fixed-template drafts, used whenever AI is off or over budget. Same claims guard as AI drafts."""
from __future__ import annotations


def draft(contact: dict, applied_role: str | None, pr: dict, auth_line: str) -> dict:
    first = (str(contact.get("name", "")).split(" ") or [""])[0] or "there"
    company = contact.get("company") or "your company"
    role = applied_role or "a role"
    job = f" (Job ID {contact['job_id']})" if contact.get("job_id") else ""
    me = pr.get("name") or "[Your name]"
    bg = pr.get("summary") or "[one line about your background]"
    win = (pr.get("achievements") or ["[one result from your profile]"])[0].rstrip(".")
    ch = contact.get("channel", "email")
    applied = f"I've applied for the {role} role{job}" if applied_role else f"I'm interested in roles at {company}"

    if ch == "linkedin_connect":
        opener = f"I've applied for the {role} role at {company}" if applied_role else f"I'm interested in roles at {company}"
        body = f"Hi {first}, {opener}. About me: {bg}. I'd like to connect. – {me}"
        if len(body) > 280:
            body = f"Hi {first}, {opener} and would like to connect. – {me}"
        return {"subject": "", "body": body}
    auth = f" {auth_line}" if auth_line and ch == "email" else ""
    if ch == "handshake":
        body = (f"Hi {first},\n\nI just applied for the {role} role{job} at {company}. About me: {bg}. Most recently: {win}.\n\n"
                f"I'd welcome any advice on next steps.\n\nThanks,\n{me}")
        return {"subject": "", "body": body}
    body = (f"Hi {first},\n\n{applied} at {company}. About me: {bg}. One result I'm proud of: {win}.{auth}\n\n"
            f"Would you have 15 minutes for a quick call?\n\nThanks,\n{me}")
    subject = f"Applied: {role}{job} – {me}" if applied_role else f"Interest in {company} – {me}"
    return {"subject": subject if ch == "email" else "", "body": body}
