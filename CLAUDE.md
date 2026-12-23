# ECE Job Alerts — instructions for Claude

Daily job-alert system for three ECE friends (May 2026 graduates, freshers). Same idea as the sibling project `~/Documents/QA Job` (reference only — **never edit it**, never share secrets/config with it).

Read `README.md` and `planning/PLAN.md` first. Then check `profiles/*.json` to see what's filled in.

## Hard rules

1. **Git identity = personal GitHub only.** This laptop's global git config is the COMPANY account. Never touch global config. This repo has local config already set:
   - user.name `vinay-repalle`, user.email `repallevinay13@gmail.com`
   - remote `origin` = `git@github-personal:vinay-repalle/ece_job_alerts.git` (SSH alias `github-personal`, key `~/.ssh/id_ed25519_personal`)
   - Before any git operation, verify with `git config --local --list`. If the remote is not `github-personal`, stop and tell the user.
2. **Never commit or push.** The user does all commits/pushes. After each change set, give a suggested commit message. Never add `Co-Authored-By` or any Claude/Anthropic mention or email to it: only the user should appear in GitHub contributors.
3. **Fully separate from QA Job.** Different repo, secrets, Pages URL, schedule. Do not import from, symlink to, or modify `QA Job`. Copying code from it once is fine.
4. **No personal data in the repo.** Friends' names, emails and phone numbers go only in `.env` / GitHub secrets, never in `profiles/*.json` (use ids like `pd`, `networking`, `third`).
5. Keep all project files inside this folder only.
6. When giving `.env` snippets in chat, put comments on their own lines (never inline).
7. Bump `CACHE` in the service worker whenever PWA app files change.

## Style
User writes quick, informal English. Keep answers short; recommend, don't survey.
