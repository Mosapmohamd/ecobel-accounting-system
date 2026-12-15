#!/usr/bin/env bash
# Dump the EcoBel database, check the dump, encrypt it, upload it over SFTP,
# and keep only the newest $KEEP_BACKUPS files on the server. Called by
# .github/workflows/weekly-backup.yml; every input comes from the environment.
# The run logs are public (public repository): print counts and sizes only,
# never a URL, host or path from the secrets.
set -euo pipefail

for name in BACKUP_DATABASE_URL BACKUP_PASSPHRASE SFTP_HOST SFTP_USER SFTP_PRIVATE_KEY SFTP_KNOWN_HOSTS; do
  if [[ -z "${!name:-}" ]]; then
    echo "::error::Secret $name is not set (see ops/backup/BACKUP.md)."
    exit 1
  fi
done
SFTP_PORT="${SFTP_PORT:-21098}" # Namecheap shared hosting SSH port
SFTP_DIR="${SFTP_DIR:-ecobel-backups}"
KEEP_BACKUPS="${KEEP_BACKUPS:-12}"
if ! [[ "$KEEP_BACKUPS" =~ ^[1-9][0-9]*$ ]]; then
  echo "::error::KEEP_BACKUPS must be a positive whole number."
  exit 1
fi
if ! [[ "$SFTP_DIR" =~ ^[A-Za-z0-9._/-]+$ ]]; then
  echo "::error::SFTP_DIR may only contain letters, digits and . _ / -"
  exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
stamp="$(date -u +%Y-%m-%dT%H%MZ)"
dump="$work/ecobel-$stamp.dump"
encrypted="$dump.gpg"

# 1. Dump the public schema (every EcoBel table) in pg_restore's custom
#    format, with the client matching the server's major version
#    (PostgreSQL 17 on Supabase; the workflow installs it).
PG_BIN="${PG_BIN:-/usr/lib/postgresql/17/bin}"
"$PG_BIN/pg_dump" --dbname="$BACKUP_DATABASE_URL" --schema=public --format=custom \
  --no-owner --no-privileges --file="$dump"

# 2. A dump pg_restore can't read is not a backup: list its contents and
#    check the core tables are in it.
"$PG_BIN/pg_restore" --list "$dump" > "$work/contents.txt"
for table in products orders customers finance_entries users; do
  if ! grep -q "TABLE DATA public $table " "$work/contents.txt"; then
    echo "::error::The dump has no data for table '$table'."
    exit 1
  fi
done
echo "Dump OK: $(grep -c 'TABLE DATA' "$work/contents.txt") tables, $(du -h "$dump" | cut -f1)."

# 3. Encrypt (AES-256). Only someone with BACKUP_PASSPHRASE can read it.
gpg --batch --yes --quiet --pinentry-mode loopback --symmetric --cipher-algo AES256 \
  --passphrase-fd 3 --output "$encrypted" "$dump" 3<<<"$BACKUP_PASSPHRASE"
rm -f "$dump"

# 4. Upload over SFTP with a pinned host key (no trust-on-first-use).
install -m 700 -d "$work/ssh"
printf '%s\n' "$SFTP_PRIVATE_KEY" > "$work/ssh/key"
printf '%s\n' "$SFTP_KNOWN_HOSTS" > "$work/ssh/known_hosts"
chmod 600 "$work/ssh/key" "$work/ssh/known_hosts"
ssh_opts=(-i "$work/ssh/key" -o UserKnownHostsFile="$work/ssh/known_hosts" -o StrictHostKeyChecking=yes
  -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=30)
# shellcheck disable=SC2153 # SFTP_HOST and SFTP_USER come from the environment (checked above)
remote="$SFTP_USER@$SFTP_HOST"

# The folder usually exists already; that "failure" is expected and hidden.
echo "mkdir $SFTP_DIR" | sftp "${ssh_opts[@]}" -P "$SFTP_PORT" -b - "$remote" > /dev/null 2>&1 || true
echo "put $encrypted $SFTP_DIR/$(basename "$encrypted")" \
  | sftp "${ssh_opts[@]}" -P "$SFTP_PORT" -b - "$remote" > /dev/null
echo "Uploaded $(basename "$encrypted") ($(du -h "$encrypted" | cut -f1))."

# 5. Keep the newest $KEEP_BACKUPS backups (file names sort by date).
mapfile -t files < <(echo "ls -1 $SFTP_DIR" | sftp "${ssh_opts[@]}" -P "$SFTP_PORT" -b - "$remote" \
  | grep -oE 'ecobel-[0-9TZ:-]+\.dump\.gpg$' | sort)
old=$(( ${#files[@]} - KEEP_BACKUPS ))
if (( old > 0 )); then
  for f in "${files[@]:0:old}"; do echo "rm $SFTP_DIR/$f"; done \
    | sftp "${ssh_opts[@]}" -P "$SFTP_PORT" -b - "$remote" > /dev/null
  echo "Removed $old old backup(s); $KEEP_BACKUPS kept."
else
  echo "${#files[@]} backup(s) on the server (keeping up to $KEEP_BACKUPS)."
fi
