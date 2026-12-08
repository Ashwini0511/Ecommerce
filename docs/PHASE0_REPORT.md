# Phase 0 report – baseline & safety

## Changes (all additive; no application source file modified)
| File | Change |
|---|---|
| `requirements.txt` | Re-encoded UTF-16 → UTF-8; added PyMySQL, cryptography, gunicorn, python-dotenv; **security bumps** (see below); Windows/py-version markers on colorama/tomli |
| `requirements-dev.txt` | new: pytest, pytest-cov, ruff, pip-audit |
| `.env.example` | new: documented env vars (consumed from Phase 1) |
| `.gitignore` | added `.venv/`, `.env`, `static/Uploads/`, `backups/`, `*.sql`, caches |
| `pytest.ini`, `tests/` | 28 characterisation tests of current routes (in-memory SQLite; real DB untouched); `known_issue` marker documents audit findings |
| `scripts/` | `db_discovery.sql` (read-only), `backup_mysql.ps1/.sh` |
| `docs/` | `DB_BACKUP_AND_DISCOVERY.md`, `SECRETS_ROTATION.md`, this report |

## pip-audit result
Original pins had known vulnerabilities (as of 2026-12-08): Flask 3.1.2 → 3.1.3, Werkzeug 3.1.3 → 3.1.9, Mako 1.3.10 → 1.3.12, python-dotenv 1.0.1 → 1.2.2, cryptography 46.0.7 → ≥50. All bumped; `pip-audit` now reports **no known vulnerabilities**; `pip check` clean; all tests pass on the bumped set. Python used: 3.14.

## Test run
`28 passed` (`.venv\Scripts\python -m pytest`). 10 of them are marked `known_issue` and deliberately assert today's insecure/buggy behaviour (plaintext passwords, open admin, upload without validation, dead URLs…). They will be flipped as each issue is fixed.

## Setup
```
python -m venv .venv ; .venv\Scripts\activate ; pip install -r requirements-dev.txt ; pytest
```

## Still open before Phase 1 (owner)
1. Rotate secrets (docs/SECRETS_ROTATION.md).
2. Run discovery + backup + restore test (docs/DB_BACKUP_AND_DISCOVERY.md) and send `discovery_output.txt`.
3. Answers to the open Q-items in IMPLEMENTATION_PLAN.md §10 (defaults apply otherwise).
4. Phase 1 sign-off (architecture refactor).
