"""Regression check that obsolete social OAuth authentication is not packaged.

CVE-2025-61783 affects social-auth-app-django versions before 5.6.0.
ServDesk uses Django's native session authentication; a future social login
feature must receive its own security review before reintroducing this package.
"""
from importlib import metadata
import os
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UnusedSocialAuthDependencyTests(unittest.TestCase):
    def test_no_direct_social_auth_requirement(self):
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        for raw_line in requirements.splitlines():
            line = raw_line.split("#", 1)[0].strip().lower().replace("_", "-")
            self.assertFalse(
                line.startswith("social-auth-app-django"),
                "Unused social authentication must not be a direct dependency",
            )

    def test_resolved_environment_does_not_install_social_auth(self):
        with self.assertRaises(metadata.PackageNotFoundError):
            metadata.version("social-auth-app-django")

    def test_no_social_auth_backend_or_django_app_enabled(self):
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'tickets.settings')
        from django.conf import settings

        self.assertNotIn("social_django", settings.INSTALLED_APPS)
        self.assertFalse(
            any("social_core" in backend or "social_auth" in backend
                for backend in getattr(settings, "AUTHENTICATION_BACKENDS", [])),
            "Social OAuth backends require an explicit security review",
        )


if __name__ == "__main__":
    unittest.main()
