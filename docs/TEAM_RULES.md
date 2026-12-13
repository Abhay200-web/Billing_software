# Team rules: how Abhay and Aby work without breaking each other's work

Read this before every task. It is for both developers and for their AI tools (Claude and Codex).
It is the short version. The full rules are in `CLAUDE.md` and `AGENTS.md`.

**Status:** rules marked **NEW** were proposed by Abhay and accepted by Aby on 2026-12-13 (`HANDOFF.md`, question A10).

## Every time you work

**1. Start from the latest `develop`.**

```
git checkout develop
git pull
git checkout -b wp/04-suppliers-abhay
```

**2. Read your section in `docs/HANDOFF.md`** and answer any open question for you.

**3. Before every commit, all three must pass.**

```
ruff check .
ruff format --check .
pytest
```

**4. Push your branch and open a pull request into `develop`.** The other developer reviews it.

## Your work and his work

| Do | Do not |
|---|---|
| Work on tasks with your name in `TRACKER.md` | Change the other developer's task without asking |
| Tick only your own task, when it is finished and tested | Tick a task that is half done |
| Use what already exists (`AGENTS.md` section 4) | Write a second version of a sum, a check or a number counter |
| **NEW:** Merge only after the other developer has looked | **NEW:** Merge your own pull request while the review is still pending |

## Shared files: say it in chat first

Two people changing one of these at once causes conflicts. The full list is in `AGENTS.md` section 3.

- `pharmacy/common/`, `pharmacy/db/engine.py`, `pharmacy/db/base.py`, `tests/conftest.py`
- `alembic/` (migrations)
- **NEW:** `pharmacy/db/models/masters.py`, `pharmacy/db/models/__init__.py`, `pharmacy/services/masters/parties.py`

Say it like this:

> I am changing `masters.py` and adding a migration for suppliers. I will merge today. Please wait, or tell me if you already changed it.

## `HANDOFF.md` and `TRACKER.md`

Both of you write in these, so they break most easily. It has already happened: a merge blanked an
answer, and another left a task with no number or description.

| Do | Do not |
|---|---|
| **NEW:** In a conflict, keep **both** sides | **NEW:** Pick "accept mine" or "accept theirs" for a whole file |
| Add your note at the top of the other developer's section | Delete or rewrite his notes and answers |
| **NEW:** Change only the lines of your own task in `TRACKER.md` | **NEW:** Delete a task's lines |

**NEW: check what you are removing before you push.** Merge `develop` into your branch, then run:

```
git fetch origin
git merge origin/develop
git diff origin/develop -- docs
```

Every line that starts with `-` is a line you are taking away. If it is not yours, put it back.

## Database changes

| Do | Do not |
|---|---|
| Pull `develop` before making a migration | Edit a migration that is already in `develop` |
| Tell the other developer you are adding one | Leave two "latest" migrations (`pytest` fails) |
| If his migration merged first, point yours at his | Change a table without a migration |

Example: you both build on `wp09_receipts`. His `wp04_offers` merges first. Before you merge, change
`down_revision` in yours from `"wp09_receipts"` to `"wp04_offers"`, then run `pytest`.

## Code

| Do it like this | Not like this |
|---|---|
| `Decimal("125.50")` | `125.50` as a `float` |
| `round_rupees(value)` from `pharmacy/common/money.py` | `round(value, 2)` |
| `select(Customer).where(Customer.code == code)` | SQL built from text |
| Rules in `pharmacy/services/`, screens only call them | Rules inside a screen |
| `with unit_of_work(session):` | Your own `commit()` and `rollback()` |
| `post(...)` to change stock | `batch.stock = 5` |
| `next_number(...)` for a document number | "Highest number plus one" |
| `raise InvalidInput("Enter the supplier name.")` | `print("error")` |

Also:

- Every business rule has a test, in the same commit.
- Every save or cancel of a business document writes the activity log.
- Every total and report leaves out cancelled bills and cancelled receipts.
- **NEW:** If you use a function whose name starts with `_` from another file, tell its owner.

## Never put these in git

Client data (`.mdb`, real names, GSTINs, phone numbers, bills), passwords, tokens or `credentials.json`.
Never change anything in the old program's folder.

## When you are not sure

Do not guess. Write the question in `HANDOFF.md` under "Questions and answers" (for each other), or in
`DECISIONS.md` (for the client), and build the rest meanwhile.
