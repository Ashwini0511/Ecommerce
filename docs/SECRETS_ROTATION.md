# Secrets rotation checklist (owner action – I cannot do this for you)

The following were committed to git history and must be treated as compromised:

| What | Where (value intentionally not shown) | Action |
|---|---|---|
| Flask `SECRET_KEY` literals (3 different) | `config.py`, `routes.py`, `db.py` | New random key per environment: `python -c "import secrets;print(secrets.token_hex(32))"`; store in `.env` / SSM. Rotating invalidates all existing sessions (fine). |
| MySQL **root** password in connection URI | `db.py` | Change the root password now; create a least-privilege app user (`GRANT SELECT,INSERT,UPDATE,DELETE ON ecommerce.* …`; migrations user separate); never use root from the app. |

Notes:
- The repository is public on GitHub if the remote is public: assume the old values are known. Removing them from history (`git filter-repo`) is optional and does **not** replace rotation.
- Code still reads these literals today (config is refactored in Phase 1); after Phase 1 values come only from environment variables. Until then, do not deploy this code anywhere public.
