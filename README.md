# Job Search Guard

A free web app that keeps a job search honest and organized: it screens postings against your own situation, logs every application, and stops outreach mistakes. It never submits an application or sends a message; you do that.

Live: https://job-search-guard.vercel.app

## What it does

1. **Screen**: rules check each posting against your profile (work authorization, years of experience, job type, titles, languages, places, words you avoid), plus canvassing, scams, duplicates and LinkedIn's pace. When AI is on, Claude scores fit 0-100 for postings no rule blocked.
2. **Apply**: you apply on the company's site and record what happened; the rules re-run first.
3. **Reach out**: only after applying, one first message per person, a daily limit and a do-not-contact list. Drafts come from Claude or a fixed template, and a claims guard rejects any number that isn't in your profile.
4. **Follow up**: one follow-up after 7 days with no reply.

Your profile and log stay in your browser (localStorage). The server is stateless.

## AI and cost

AI is optional. Without `ANTHROPIC_API_KEY` the app runs on rules and templates. With a key, spending is capped per server instance by `MODEL_DAILY_BUDGET_USD` (default 0.50) and `MODEL_CALLS_PER_VISITOR_PER_HOUR` (default 12). Instances don't share memory, so set a spend limit on the key's Anthropic workspace as the hard ceiling. `CYCLE_PAUSED=1` stops everything.

## Run locally

```
pip install -r requirements.txt pytest
python api/index.py 8700      # http://127.0.0.1:8700
python -m pytest tests        # rules, claims guard, templates, spending limits
```

`eval/postings.jsonl` is a 32-posting labeled test set for the example profile; the Test set tab runs it.

Built from [Application Cycle Guard](https://application-cycle-guard.vercel.app), a single-user version made for a course project.
