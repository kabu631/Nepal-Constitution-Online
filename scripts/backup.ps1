# Dump the database, restore the dump into a scratch database to prove that it works, and copy the source PDFs.
#   powershell -File scripts/backup.ps1 [-To D:\backups] [-Keep 14]
# -Keep deletes the oldest dated folders made by this script beyond that number. Without it everything is kept.
param([string]$To = "$PSScriptRoot\..\data\processed\backups", [string]$PgBin = "C:\Program Files\PostgreSQL\18\bin",
      [string]$Server = "postgresql://nce@127.0.0.1:5433", [string]$Database = "constitution", [int]$Keep = 0)
$ErrorActionPreference = "Stop"
$dir = Join-Path $To (Get-Date -Format "yyyy-MM-dd_HHmmss")
New-Item -ItemType Directory -Force $dir | Out-Null
$dump = "$dir\constitution.dump"
& "$PgBin\pg_dump.exe" --format=custom --file $dump "$Server/$Database"
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }

function Get-RowCount([string]$Db) {
  $tables = & "$PgBin\psql.exe" -X -At -c "select tablename from pg_tables where schemaname='public' order by 1" "$Server/$Db"
  if ($LASTEXITCODE -ne 0) { throw "The tables of $Db could not be read" }
  $sql = ($tables | ForEach-Object { "select '$_', count(*) from public.$_" }) -join " union all "
  (& "$PgBin\psql.exe" -X -At -c "$sql order by 1" "$Server/$Db") -join "`n"
}

# a backup that has never been restored is only a hope
$scratch = "restore_check_$PID"
& "$PgBin\createdb.exe" --maintenance-db="$Server/postgres" $scratch
if ($LASTEXITCODE -ne 0) { throw "The scratch database could not be made" }
try {
  & "$PgBin\pg_restore.exe" --exit-on-error -d "$Server/$scratch" $dump
  if ($LASTEXITCODE -ne 0) { throw "The dump could not be restored" }
  $restored = Get-RowCount $scratch
  if (-not $restored -or $restored -ne (Get-RowCount $Database)) { throw "The restored rows differ from the database. If readers were active, run it again." }
} finally {
  & "$PgBin\dropdb.exe" --if-exists --maintenance-db="$Server/postgres" $scratch
}

Copy-Item "$PSScriptRoot\..\data\source_documents" "$dir\source_documents" -Recurse
if ($Keep -gt 0) {
  Get-ChildItem $To -Directory | Where-Object { $_.Name -match '^\d{4}-\d\d-\d\d_\d{6}$' -and (Test-Path "$($_.FullName)\constitution.dump") } |
    Sort-Object Name -Descending | Select-Object -Skip $Keep | Remove-Item -Recurse -Force
}
Write-Output "Saved and restored as a check ($(($restored -split "`n").Count) tables): $dir. Restore with: pg_restore --clean --if-exists -d <database> constitution.dump"
