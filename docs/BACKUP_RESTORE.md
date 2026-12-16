# SQLite backup and isolated restore rehearsal

The local ServDesk database lives in the Docker Compose `tickets_data` named
volume at `/data/db.sqlite3`. **Never** use `docker compose down -v` when
preserving test or customer data.

## Create a snapshot without stopping Django

From the Tickets checkout on your Mac, after updating to a revision with the
backup script:

```bash
mkdir -p backups
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
docker compose exec -T web python scripts/sqlite_backup.py backup \
  --source /data/db.sqlite3 --output "/tmp/tickets-$STAMP.sqlite3"
docker compose cp "web:/tmp/tickets-$STAMP.sqlite3" "./backups/tickets-$STAMP.sqlite3"
chmod 600 "./backups/tickets-$STAMP.sqlite3"
python3 scripts/sqlite_backup.py verify \
  --snapshot "./backups/tickets-$STAMP.sqlite3"
```

Only after checking the local snapshot exists and passes verification, remove
the temporary copy **in the container**, not the persistent database:

```bash
docker compose exec -T web rm "/tmp/tickets-$STAMP.sqlite3"
```

The script uses SQLite's online backup API, refusing to overwrite an existing
snapshot and never opening the live database for writes. The verification step
copies the snapshot into a temporary directory, checks SQLite integrity and
reads its schema. Neither action overwrites an existing database.

## Recovery and limitations

This is an isolated *database integrity rehearsal*, **not** a claim that the
whole Django application has been restored or that its login, assets, or
knowledge-base flows work. Keep encrypted off-device backups for real recovery.
Record snapshot time, source commit, environment, verification outcome and
location in an operator runbook; never commit customer backups to GitHub.

A real restore requires an approved maintenance window, a separate service and
volume, migrations compatible with the snapshot, and workflow verification.
Do not overwrite `/data/db.sqlite3` on a running instance. Restore drills and
retention/deletion policy remain follow-up tasks.

## Automated validation

```bash
python3 -m unittest discover -s tests -p 'test_sqlite_backup.py' -v
```

All test records are synthetic SQLite data created in temporary directories.

## Django-level isolated restore verification (Sprint 19B.2)

After creating a snapshot, verify **Django migrations, system checks, core ORM
models and their foreign-key joins** against a disposable copy:

```bash
# From a local Python environment with requirements.txt installed:
python scripts/django_restore_smoke.py --snapshot backups/tickets-YYYYMMDDTHHMMSSZ.sqlite3
# Optional: validate synthetic sign-in and module RBAC on the disposable copy
python scripts/django_restore_smoke.py --snapshot backups/tickets-YYYYMMDDTHHMMSSZ.sqlite3 --authenticated

# Or inside an isolated test container with an explicitly mounted snapshot.
```

This verification creates a **temporary copy**, points `DJANGO_DB_PATH` at the
copy before Django initializes, and reads it without modifying the original
snapshot or the live Compose volume. It also performs in-process Django HTTP
GET smoke checks against the restored copy: the login and dashboard pages must
render successfully and anonymous access to tickets, inventory, projects, and
knowledge must redirect to login. With `--authenticated`, it creates temporary
synthetic accounts **only in the isolated copy**, tests password-based sign-in,
checks that a temporary superuser can open all four modules, and ensures an
unprivileged synthetic account receives 403 responses. This is not a production
credential test, real-browser test, or deployment validation. No external listener
is started. The supplied snapshot and live Compose volume remain unchanged.
It does not print customer records or credentials. Pending migrations, broken foreign keys or ORM schema errors cause
failure. The snapshot must correspond to the application code/migrations being
tested.

The synthetic CI rehearsal runs under Python 3.12 and inside an isolated
Python 3.15 Docker Compose test service. It creates a temporary migrated Django database,
populates one ticket, asset, project and knowledge article, takes an online
backup, validates the restored ORM queries, and confirms the source was unchanged.
It does not modify production or local persistent database files.

A complete operator disaster-recovery rehearsal still needs a separate isolated
web container, real-browser checks, deployment configuration validation, backup
scheduling and approved retention rules. Do not substitute the integrity test for that full drill.
