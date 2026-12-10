# Pharmacy Billing System: rebuild

Rebuild of the VB6 `Pharmacy.exe` (pharmacy and surgical distribution billing) as a Windows desktop application in **Python 3.11, PySide6, and SQLite**. New features: receipt PDF download and backup to Google Drive.

Developers: **Abhay** (Developer 1) and **Aby** (Developer 2).

## Start here

| Read | Why |
|---|---|
| `CLAUDE.md` | Rules for working on this repo, including with Claude (Abhay) |
| `AGENTS.md` | The same rules for Codex (Aby), plus what is already built and what not to touch |
| `docs/HANDOFF.md` | News and to-dos between the two developers. Read it after every pull |
| `docs/SRS.md` | What the system must do, and the decisions still open (section 11) |
| `docs/TRACKER.md` | What to build, in which order, and who builds it. Start with "Start here" |
| `docs/DECISIONS.md` | Open decisions for the owners and the client, and which tasks each one blocks |
| `docs/FOLDER_STRUCTURE.md` | Where each file goes |
| `docs/legacy-form-inventory.md` | Every legacy form, and the work package that rebuilds it |
| `docs/legacy-feature-documentation.md` | Business rules and known problems of the old system |
| `docs/legacy-schema.md` | All legacy tables and columns |
| `requirements.txt`, `requirements-dev.txt` | Packages to install |

## Setup (first day, on each PC)

1. Install Python 3.11 (64-bit) from python.org. Tick "Add python.exe to PATH".
2. Optional: the Microsoft Access Database Engine 64-bit driver. There is no data migration (decision Q9); the driver is needed only to read legacy copies for anonymised test examples (WP00-7, Abhay).
3. Clone the repo and switch to `develop`:
   ```
   git clone <repo-url>
   cd NewApp
   git checkout develop
   git pull
   ```
4. Create the environment and install the packages:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   python -m pip install -r requirements-dev.txt
   ```
5. Check the setup (available after WP00-2):
   ```
   python -m pharmacy
   pytest
   ruff check .
   ```

## Daily workflow

1. **Pull** `develop`: `git checkout develop` then `git pull`. Then read your section of `docs/HANDOFF.md`.
2. **Pick your task** in `docs/TRACKER.md`. Only tasks with your name are yours.
3. **Branch**: `git checkout -b wp/01-security` (use the number and name of your work package).
4. **Build and test**: `pytest` and `ruff check .` must pass before each commit.
5. **Commit** with the task ID at the start:
   ```
   WP01-B2: add PBKDF2 password hashing and login service
   ```
6. **Tick your own finished tasks** in `docs/TRACKER.md` in the same commit (`[ ]` to `[x]`). Never tick the other developer's tasks.
7. **Push** the branch and open a PR into `develop`. The other developer reviews and approves.
8. **Merge** only when CI passes and the PR is approved.

### Rules

- Nobody commits directly to `develop`.
- A task is done when its code and tests pass **and** the PR is merged. A commit alone is not enough.
- Shared files (listed in `docs/FOLDER_STRUCTURE.md`) are edited by one person at a time. Announce it in chat first.
- Never commit client data, legacy files, `.mdb` files, real bills, passwords, or Google credentials. Check `git status` before each commit.
- If a requirement is unclear, check `docs/SRS.md` section 11. Do not guess. Ask in chat.

## Legacy files

The original VB6 system stays in its folder on the PC, read only. The migration tool reads copies of the `.MDB` files (`tools/legacy-reference/`, not committed) and never writes to them.
