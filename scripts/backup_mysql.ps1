<#
 Full logical backup of the MySQL database with mysqldump (Windows / PowerShell).
 Usage:  $env:MYSQL_PWD = '<password>'   # session only; do not hard-code or commit
         .\scripts\backup_mysql.ps1 -DbName ecommerce -DbUser backup_user [-DbHost localhost] [-OutDir backups]
 Output: backups\<db>_<timestamp>.sql  (+ .sha256). backups/ and *.sql are git-ignored.
 The password is read from the MYSQL_PWD environment variable and is never printed.
#>
param(
  [Parameter(Mandatory)][string]$DbName,
  [Parameter(Mandatory)][string]$DbUser,
  [string]$DbHost = 'localhost',
  [string]$OutDir = 'backups'
)
if (-not $env:MYSQL_PWD) { throw 'Set $env:MYSQL_PWD for this session first.' }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$file = Join-Path $OutDir "${DbName}_$stamp.sql"
mysqldump --host=$DbHost --user=$DbUser --single-transaction --routines --triggers --events `
  --default-character-set=utf8mb4 --result-file=$file $DbName
if ($LASTEXITCODE -ne 0) { throw "mysqldump failed ($LASTEXITCODE)" }
(Get-FileHash $file -Algorithm SHA256).Hash | Out-File "$file.sha256" -Encoding ascii
Write-Host "Backup written: $file ($([math]::Round((Get-Item $file).Length/1KB,1)) KB)"
Write-Host "Next: restore it into a SCRATCH database to prove it works (docs/DB_BACKUP_AND_DISCOVERY.md)."
