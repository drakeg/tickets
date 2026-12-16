"""Guard against CVE-2025-61783 in Djoser's social-auth dependency.

Djoser depends on social-auth-app-django even though ServDesk does not enable
social authentication. Verify the resolved version cannot be vulnerable.
"""
from importlib import metadata
from pathlib import Path
import os
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SocialAuthDependencySecurityTests(unittest.TestCase):
    def test_direct_floor_protects_djoser_transitive_dependency(self):
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn(
            "social-auth-app-django>=5.6.0",
            [line.split("#", 1)[0].strip().lower().replace("_", "-")
             for line in requirements.splitlines()],
            "Djoser's transitive social-auth dependency must have a patched floor",
        )

    def test_resolved_environment_installs_only_patched_social_auth(self):
        installed = metadata.version("social-auth-app-django")
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:\.post\d+)?", installed)
        self.assertIsNotNone(match, f"Cannot verify social-auth release: {installed}")
        release = tuple(map(int, match.groups()))
        self.assertGreaterEqual(
            release, (5, 6, 0),
            f"CVE-2025-61783: installed social-auth-app-django {installed} is unsafe",
        )

    def test_social_auth_backend_remains_disabled(self):
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tickets.settings")
        from django.conf import settings
        self.assertNotIn("social_django", settings.INSTALLED_APPS)
        self.assertFalse(
            any("social_core" in backend or "social_auth" in backend
                for backend in getattr(settings, "AUTHENTICATION_BACKENDS", [])),
            "Social OAuth backends require an explicit security review",
        )


if __name__ == "__main__":
    unittest.main()
