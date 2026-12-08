#!/usr/bin/env bash
# Full logical backup (Linux/EC2). Usage: MYSQL_PWD=... ./scripts/backup_mysql.sh <db> <user> [host] [outdir]
# Password comes from the MYSQL_PWD env var and is never printed. Output is git-ignored.
set -euo pipefail
DB="${1:?db name}"; USER_="${2:?db user}"; HOST="${3:-localhost}"; OUT="${4:-backups}"
: "${MYSQL_PWD:?set MYSQL_PWD for this session}"
mkdir -p "$OUT"; F="$OUT/${DB}_$(date +%Y%m%d_%H%M%S).sql"
mysqldump --host="$HOST" --user="$USER_" --single-transaction --routines --triggers --events \
  --default-character-set=utf8mb4 --result-file="$F" "$DB"
sha256sum "$F" > "$F.sha256"
echo "Backup written: $F"
