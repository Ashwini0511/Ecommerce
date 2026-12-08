# Database discovery, backup & restore test (Phase 0)

Nothing here changes data. All steps are read-only or create new files/scratch databases.

## 1. Discovery (read-only)
```
mysql -u <user> -p <dbname> < scripts/db_discovery.sql > discovery_output.txt
```
(`alembic_version` / `products` lines may error if those tables don't exist – harmless; remove them or ignore.)
Send `discovery_output.txt` for review. It contains structure, row counts, category counts and a plaintext-vs-hashed password *count* (never password values).

## 2. Backup
PowerShell: `$env:MYSQL_PWD='…'; .\scripts\backup_mysql.ps1 -DbName ecommerce -DbUser <user>`
Linux: `MYSQL_PWD=… ./scripts/backup_mysql.sh ecommerce <user>`
Use a dedicated read-only backup user if possible (`GRANT SELECT, LOCK TABLES, SHOW VIEW, EVENT, TRIGGER ON ecommerce.* TO 'backup_user'@'localhost';`).
Keep the dump **outside** git and OneDrive-synced public folders if it holds real customer data (it contains password values).

## 3. Restore test (mandatory before any migration)
```
mysql -u <admin> -p -e "CREATE DATABASE ecommerce_restore_test CHARACTER SET utf8mb4;"
mysql -u <admin> -p ecommerce_restore_test < backups\ecommerce_<timestamp>.sql
mysql -u <admin> -p ecommerce_restore_test -e "SELECT COUNT(*) FROM user; SELECT COUNT(*) FROM seller;"
```
Compare counts with the source. Drop the scratch DB afterwards (`DROP DATABASE ecommerce_restore_test;`) – only that scratch DB.

## 4. Rules for later phases
- Existing Alembic revision `d4672cd27a8e` drops table `product`: **do not run it**.
- Every migration: review `flask db upgrade --sql`, rehearse on the restored copy, take a fresh backup (RDS: snapshot) right before applying.
