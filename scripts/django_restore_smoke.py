"""Verify a ServDesk SQLite snapshot against Django in a disposable directory.

Never writes to the supplied snapshot or the live configured database. This is
an application/schema-read smoke test, not a full interactive restore drill.
"""
import argparse
import io
import os
import secrets
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.sqlite_backup import _integrity_check


def rehearse(snapshot, authenticated=False):
    snapshot = Path(snapshot).expanduser().resolve(strict=True)
    if not snapshot.is_file():
        raise ValueError("Snapshot must be a regular file")
    with tempfile.TemporaryDirectory(prefix="servdesk-django-restore-") as temp:
        restored = Path(temp) / "isolated.sqlite3"
        shutil.copyfile(snapshot, restored)
        _integrity_check(restored)

        # Set the DB path before importing Django settings or ORM models.
        os.environ["DJANGO_DB_PATH"] = str(restored)
        os.environ.setdefault("DJANGO_DEBUG", "true")
        os.environ.setdefault("DJANGO_SECRET_KEY", "temporary-restore-check-only")
        os.environ["DJANGO_SETTINGS_MODULE"] = "tickets.settings"
        import django
        django.setup()

        from django.conf import settings
        from django.core.management import call_command
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.contrib.auth import get_user_model
        from inventory.models import Server
        from issues.models import Issue, IssueChange, Priority
        from knowledgebase.models import Article
        from projects.models import Project

        if Path(settings.DATABASES["default"]["NAME"]).resolve() != restored.resolve():
            raise RuntimeError("Refusing to inspect a non-isolated database")
        call_command("check", stdout=io.StringIO())
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if pending:
            raise RuntimeError("Restored snapshot has unapplied Django migrations")
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA foreign_key_check")
            if cursor.fetchone():
                raise RuntimeError("Restored snapshot has broken foreign keys")

        # Exercise real ORM queries and key joins without printing record details.
        for model in (get_user_model(), Priority, IssueChange):
            model.objects.exists()
        for queryset in (
            Issue.objects.select_related("priority", "assigned"),
            Project.objects.select_related("assigned"),
            Server.objects.select_related("os", "vendor", "cluster"),
            Article.objects.select_related("source_issue"),
        ):
            list(queryset[:1])
        # Exercise URL routing, template rendering and the auth boundary using
        # Django's in-process client. Only the disposable restored copy is used.
        from django.test import Client, override_settings
        from django.urls import reverse

        client = Client(enforce_csrf_checks=True)
        with override_settings(ALLOWED_HOSTS=["testserver"]):
            for url in (reverse("login"), reverse("dashboard:index")):
                response = client.get(url)
                if response.status_code != 200:
                    raise RuntimeError("Restored application HTTP smoke check failed")
            for url in (
                reverse("issues:index"),
                reverse("inventory:index"),
                reverse("projects:index"),
                reverse("knowledgebase:index"),
            ):
                response = client.get(url)
                if response.status_code != 302 or "/login/" not in response["Location"]:
                    raise RuntimeError("Restored application access boundary failed")
        if authenticated:
            # Synthetic credentials and records are created ONLY inside the
            # disposable restored copy after its location and schema checks.
            # Do not use real users or change the caller's snapshot.
            User = get_user_model()
            username = "restore-smoke-" + secrets.token_hex(8)
            password = secrets.token_urlsafe(32)
            operator = User.objects.create_superuser(
                username=username, email="", password=password,
            )
            unauthorised = User.objects.create_user(
                username=username + "-reader", password=secrets.token_urlsafe(32),
            )
            with override_settings(ALLOWED_HOSTS=["testserver"]):
                client = Client(enforce_csrf_checks=True)
                if not client.login(username=username, password=password):
                    raise RuntimeError("Restored application synthetic login failed")
                for url in (
                    reverse("issues:index"),
                    reverse("inventory:index"),
                    reverse("projects:index"),
                    reverse("knowledgebase:index"),
                ):
                    if client.get(url).status_code != 200:
                        raise RuntimeError("Restored authenticated module HTTP check failed")
                client.logout()
                client.force_login(unauthorised)
                for url in (
                    reverse("issues:index"),
                    reverse("inventory:index"),
                    reverse("projects:index"),
                    reverse("knowledgebase:index"),
                ):
                    if client.get(url).status_code != 403:
                        raise RuntimeError("Restored module permission boundary failed")
                client.logout()
            # No real source records were modified. Both test accounts and
            # session data disappear with the disposable restored database.
        connection.close()
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--authenticated", action="store_true",
                        help="Test synthetic sign-in and module permissions in the isolated copy")
    args = parser.parse_args(argv)
    try:
        rehearse(args.snapshot, authenticated=args.authenticated)
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
        parser.exit(1, f"Restore rehearsal failed: {error}\n")
    print("Isolated Django schema, migrations and ORM restore rehearsal passed; HTTP and anonymous access checks passed")
    if args.authenticated:
        print("Synthetic authenticated module and permission checks passed")


if __name__ == "__main__":
    main()
