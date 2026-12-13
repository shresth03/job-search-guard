"""Claims guard: checks every outreach draft in code before a person sees it.

The model (or the template) drafts; this file decides whether the draft may reach the approval screen.
"""
from __future__ import annotations

import re

from .profile import AUTH_WORDS, NUM, approved_numbers, norm_num


def check_draft(text: str, contact: dict, applied_role: str | None, settings: dict, pr: dict) -> list[dict]:
    problems: list[dict] = []
    for phrase in pr.get("never_say", []):
        if phrase and phrase.lower() in text.lower():
            problems.append({"id": "C1", "name": "Phrase you never use", "reason": f"Contains '{phrase}', which is on your never-say list."})

    ok = approved_numbers(pr) | {norm_num(n) for n in re.findall(r"\d+", str(contact.get("job_id", "")))}
    for m in NUM.finditer(text):
        tok = m.group(0).strip()
        if norm_num(tok) in ok:
            continue
        problems.append({"id": "C2", "name": "Number not in your profile", "reason": f"'{tok}' doesn't appear in your profile's achievements. Add it there if it's true."})

    says_applied = re.search(r"\b(i('| ha)ve|i) (just )?applied\b|\bapplied for\b|\bmy application\b", text, flags=re.I)
    if says_applied and not applied_role:
        problems.append({"id": "C3", "name": "Claims an application", "reason": "The draft says 'I applied' but there is no application on record."})

    if pr.get("mention_auth") and str(contact.get("channel", "email")).lower() == "email" \
            and not re.search(AUTH_WORDS[pr["work_auth"]], text, flags=re.I):
        problems.append({"id": "C4", "name": "Work authorization missing", "reason": "Your profile says emails state your work authorization; this one doesn't."})

    first = str(contact.get("name", "")).split(" ")[0]
    if first and first.lower() not in text.lower():
        problems.append({"id": "C5", "name": "Wrong or missing name", "reason": f"The draft does not greet {first} by name."})

    if str(contact.get("channel", "")).lower() == "linkedin_connect" and len(text.strip()) > settings["linkedin_note_max_chars"]:
        problems.append({"id": "C6", "name": "Too long for a connection note", "reason": f"{len(text.strip())} characters; LinkedIn connection notes allow {settings['linkedin_note_max_chars']}."})
    return problems
