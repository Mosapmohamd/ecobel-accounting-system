# EcoBel weekly database backup

Every Sunday at 03:17 Cairo time, GitHub Actions dumps the shared EcoBel
database (Supabase, schema `public`), checks the dump, encrypts it with
AES-256 and uploads it to the Namecheap host over SFTP. The newest 12 copies
(about three months) are kept; older ones are deleted. Nothing readable is
stored on GitHub or on the host.

The workflow is `.github/workflows/weekly-backup.yml`; the script is
`ops/backup/backup.sh`. This repository is public: the secrets below stay
hidden (GitHub masks them in logs too), the logs show only counts and sizes,
and the job runs only in `Mosapmohamd/ecobel-accounting-system`, never in a
fork.

## One-time setup

### 1. On the Namecheap host (cPanel)

1. **SSH Access → Manage SSH Keys → Generate a New Key** (or import one), then
   **Authorize** it. Download the private key. Namecheap shared hosting
   listens for SSH on port **21098**.
2. Get the host key from your computer so the workflow only ever talks to
   your server:

   ```bash
   ssh-keyscan -p 21098 your-server.web-hosting.com
   ```

   Copy every line it prints.

### 2. In Supabase

Database → Connect → **Session pooler** connection string (port 5432; GitHub's
runners have no IPv6, so the direct `db.<ref>.supabase.co` host won't work).
Add `?sslmode=require` at the end.

### 3. In ecobel-accounting-system: Settings → Secrets and variables → Actions

| Secret | Value |
|---|---|
| `BACKUP_DATABASE_URL` | the session pooler URL from step 2 |
| `BACKUP_PASSPHRASE` | a long random passphrase: `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `SFTP_HOST` | e.g. `your-server.web-hosting.com` |
| `SFTP_PORT` | `21098` |
| `SFTP_USER` | your cPanel username |
| `SFTP_PRIVATE_KEY` | the whole private key file from step 1 |
| `SFTP_KNOWN_HOSTS` | the `ssh-keyscan` lines from step 1 |

Optional **variables**: `SFTP_DIR` (default `ecobel-backups`, a folder in the
cPanel home, outside `public_html`) and `KEEP_BACKUPS` (default `12`).

**Store `BACKUP_PASSPHRASE` somewhere outside GitHub too** (a password
manager). Without it the backups can't be opened, and GitHub never shows a
secret again once saved.

### 4. First run

Actions → **Weekly database backup** → **Run workflow**. It should end green
with `Dump OK`, `Uploaded …` and the number of backups kept. Then check the
file exists in cPanel → File Manager → `ecobel-backups`.

GitHub emails you when a scheduled run fails. GitHub also pauses scheduled
workflows in a repository with no activity for 60 days; a commit, or
re-enabling it from the Actions tab, starts it again.

## Restoring

Practice this once, before you need it.

```bash
# 1. Download the file from cPanel → File Manager → ecobel-backups
# 2. Decrypt it (asks for BACKUP_PASSPHRASE)
gpg --decrypt --output ecobel.dump ecobel-2026-12-20T0117Z.dump.gpg

# 3. See what's inside
pg_restore --list ecobel.dump | head

# 4. Restore into an EMPTY database (a new Supabase project, or a local one),
#    never straight over the live one
pg_restore --dbname="postgresql://…/postgres?sslmode=require" --no-owner --no-privileges ecobel.dump
```

`schema "public" already exists` during step 4 is expected and harmless. Use
PostgreSQL 17 client tools (`pg_restore --version`). After restoring into a
new Supabase project, check row-level security as in
`docs/DATABASE_SCHEMA_MANAGEMENT.md` (step 6).
