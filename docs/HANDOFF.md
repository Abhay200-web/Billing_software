# Handoff notes between Abhay and Aby

News that the other developer must act on. Read this file **at the start of every session, after pulling `develop`**.

**How it works**

- Every branch that creates something the other developer must know about adds an entry here, in the same branch. Examples: a new shared file, a new migration, a call to add, something to fix, a task that is now unblocked.
- Newest entries go at the top of each section.
- When you have done an item, change `[ ]` to `[x]` in your own branch, and add the date.
- Lasting rules belong in `AGENTS.md` and `CLAUDE.md`. This file is for news and to-dos.

---

## For Aby

### 2026-12-10, from Abhay: WP01-B3 (activity log), branch `wp/01-activity-log`

- [ ] **Turn on the log file when the app starts.** In `pharmacy/ui/app.py` (your shared file), call `configure_logging(data_folder)` from `pharmacy/common/logging_setup.py` before the window opens. It writes `<data folder>\logs\billing.log`. Use `suggest_data_folder()` from `pharmacy/db/engine.py` until WP02-B1 remembers the chosen folder.
- [ ] **Log every save and cancel in your services** (CLAUDE.md rule 10). Call `activity.log(session, user, screen, action, details)` from `pharmacy/services/security/activity.py`, **before** your service commits, so the entry is saved or undone together with the work. Example: `activity.log(session, user, "purchase", "Save purchase", "invoice 123")`. Never put a password in `details`.
- [ ] **WP01-T1 can start once this branch is merged.** All three WP1 backend tasks (B1, B2, B3) will then be on `develop`. Build on `create_first_administrator()` in `users.py`. The log is part of WP01-T1 ("log tests"). Most cases already have tests in `tests/core/security/`, so add the cases that are missing instead of repeating them.
- [ ] **New shared files:** `pharmacy/common/logging_setup.py` and `pharmacy/services/security/permissions.py` (`require_administrator()`, for any service that only administrators may use).
- [ ] **New migration:** `wp01_activity_log`. Pull `develop` before you create a migration, so yours goes on top.

### 2026-12-10, from Abhay: review of WP00-2 (PR #7)

- [ ] **Tick WP00-2** in `docs/TRACKER.md`, in your next branch. It is merged, but not ticked. Only you may tick your tasks.
- [ ] **Branch names:** use `wp/<nn>-<name>` (for example `wp/00-ci`), not `aby/features`. See `AGENTS.md` section 2.
- [ ] **`requirements.lock.txt` starts with a hidden BOM character** (PowerShell adds it when it writes a file with `>`). pip copes, but please save it as plain UTF-8. For example: `python -m pip freeze | Out-File -Encoding utf8NoBOM requirements.lock.txt` in PowerShell 7, or write the file from Git Bash.
- [ ] **Next task: WP00-4 (CI).** A GitHub Actions workflow that runs `ruff check .`, `ruff format --check .` and `pytest` on every PR to `develop`. Done when a deliberately failing test makes the PR check fail.

### Still open (see `AGENTS.md` section 8)

- WP02-B1: agree with Abhay how the chosen data folder is remembered outside the database.
- WP03-B4 and WP03-B2 both list the store master: agree who builds it.
- Dropping WP17 and adding opening stock and opening balance tasks: to agree together.

---

## For Abhay

_No open items._
