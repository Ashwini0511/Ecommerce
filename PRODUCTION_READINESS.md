# PRODUCTION_READINESS.md

**Verdict: NOT production-ready.** Blocking items: plaintext passwords, unauthenticated admin actions, hard-coded secrets/DB credentials, debug mode, no WSGI/HTTPS/deployment setup, no working migration path for the active app.

Legend: ❌ missing · 🟡 partial · ✅ present

| # | Area | Status | Current state (file) | Required for production |
|---|---|---|---|---|
| 1 | Application factory & env config | ❌ | module-level `app`, `config.py` literals, `DEBUG=True` | `create_app(config_name)`; `Config/Dev/Prod/Test` classes reading env; `.env` via python-dotenv in dev only; fail-fast if `SECRET_KEY`/`DATABASE_URL` absent in prod. |
| 2 | WSGI server | ❌ | `run.py` → Flask dev server with `debug=True` | `wsgi.py` exposing `app`; **Gunicorn** (`-w 2*CPU+1`, `--bind unix:/run/ecom.sock`) under **systemd**. (Gunicorn 22 is installed locally but not in requirements.) |
| 3 | Reverse proxy | ❌ | none | **Nginx**: proxy to socket, serve `/static/` & uploads directly with cache headers, `client_max_body_size`, gzip, security headers; Flask `ProxyFix` for correct scheme/IP. |
| 4 | HTTPS | ❌ | none | Domain + **Let's Encrypt/certbot** (auto-renew), HTTP→HTTPS redirect, HSTS, `SESSION_COOKIE_SECURE=True`. Or ALB + ACM if using load balancer. |
| 5 | Secrets | ❌ | 3 hard-coded keys + DB root password in git history | Env vars / AWS SSM Parameter Store or Secrets Manager; rotate everything already committed; add `.env` (file) to `.gitignore` (currently only `.env/` dir is ignored); `.env.example` committed. |
| 6 | Database | 🟡 | SQLite in active app; MySQL root/no-password-policy in legacy | **MySQL 8** (RDS recommended, or local MySQL on EC2) with dedicated app user, `utf8mb4`, `pool_pre_ping`, `pool_recycle=280`, private subnet/SG only from the app host; PyMySQL + cryptography in requirements. |
| 7 | Migrations | ❌ | one legacy migration, `db.create_all()` on import in `app.py` | Remove `create_all()` from import; `Migrate(app, db)` in factory; regenerate a **baseline migration** from `models.py`; deploy step `flask db upgrade`. Needs your answer on whether any existing data must be preserved. |
| 8 | Backups | ❌ | none | RDS automated backups + snapshots (7–30 d PITR) or nightly `mysqldump` → S3 (lifecycle + encryption); periodic **restore test**; back up uploads too. |
| 9 | Static & uploads | 🟡 | `static/` served by Flask; uploads to `static/Uploads` (missing dir) | nginx serves static; uploads on EBS dir outside code tree, or **S3 (+CloudFront)** so multiple instances/redeploys don't lose files; validate/resize images. |
| 10 | Logging | ❌ | `print`-less; nothing configured | `logging.dictConfig`, rotating file or stdout→journald/CloudWatch, request IDs, no PII/passwords, error-level alerts. Custom 404/500 pages. |
| 11 | Monitoring | ❌ | none | `/healthz` endpoint (DB ping); CloudWatch agent (CPU, disk, memory, logs) + alarms; uptime check; optional Sentry. |
| 12 | Security hardening | ❌ | see BUG_REPORT §A | Hash passwords, RBAC, CSRF, rate-limit, upload validation, headers (Talisman/nginx), dependency scan in CI. |
| 13 | Tests & CI | ❌ | none | pytest + factory-based fixtures (SQLite in-memory), tests for auth, RBAC, product CRUD, uploads; GitHub Actions: lint (ruff), tests, `pip-audit`. |
| 14 | Containerisation (optional) | ❌ | none | Dockerfile + docker-compose (app, nginx, mysql) – only if you want it; plain systemd works fine on a single EC2. |
| 15 | Email | ❌ | none | SES/SMTP for password reset & order mails (needs your provider choice). |

## AWS EC2 deployment blueprint (proposed – to be confirmed)

1. **Network:** VPC; EC2 (Ubuntu 22.04/24.04 LTS, t3.small+) in public subnet; Security Group: 80/443 from anywhere, 22 from your IP only; RDS MySQL in private subnet, SG allows 3306 only from the EC2 SG.
2. **Server setup:** non-root `deploy` user; `python3-venv`, `nginx`, `certbot`, `git`; app in `/opt/ecommerce`, venv in `/opt/ecommerce/venv`, uploads in `/var/lib/ecommerce/uploads`.
3. **Config:** `/etc/ecommerce/ecommerce.env` (mode 600, root:deploy) with `FLASK_ENV=production`, `SECRET_KEY`, `DATABASE_URL=mysql+pymysql://…`, `UPLOAD_FOLDER`.
4. **Service:** `ecommerce.service` (systemd) running `gunicorn wsgi:app`, `Restart=on-failure`, `EnvironmentFile=`.
5. **Nginx:** site file proxying to the socket; `/static/` alias; certbot `--nginx`.
6. **Release:** `git pull` → `pip install -r requirements.txt` → `flask db upgrade` → `systemctl restart ecommerce` (script it; later GitHub Actions + SSM/SSH).
7. **Ops:** CloudWatch agent, daily DB backup + S3 sync of uploads, `unattended-upgrades`, fail2ban, Elastic IP + Route 53 record.

## Exit criteria for "production-ready"
- [ ] All Critical/High items in BUG_REPORT closed
- [ ] Single canonical app with factory + wsgi entry
- [ ] Secrets rotated and out of repo
- [ ] Migrations apply on an empty MySQL DB and on a copy of real data
- [ ] Tests green in CI, `pip-audit` clean
- [ ] HTTPS + security headers verified (e.g. SSL Labs / securityheaders)
- [ ] Backup **restore** rehearsed; health check + alarms live
