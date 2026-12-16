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




class RequestsDependencySecurityTests(unittest.TestCase):
    """CVE-2024-47081: require requests >= 2.32.4 in manifests and environments."""

    @staticmethod
    def release(version):
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:\.post\d+)?", version)
        if match is None:
            raise ValueError(f"Cannot verify requests release: {version}")
        return tuple(map(int, match.groups()))

    @staticmethod
    def pinned_version():
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        pinned = [
            line.split("#", 1)[0].strip().partition("==")[2].strip()
            for line in requirements.splitlines()
            if line.split("#", 1)[0].strip().lower().startswith("requests==")
        ]
        if len(pinned) != 1:
            raise AssertionError("Expected one exact requests version pin")
        return pinned[0]

    def test_manifest_pin_is_patched(self):
        self.assertGreaterEqual(
            self.release(self.pinned_version()), (2, 32, 4),
            "CVE-2024-47081: requests requirement must exclude vulnerable versions",
        )

    def test_installed_version_matches_secure_pin(self):
        installed = metadata.version("requests")
        self.assertGreaterEqual(
            self.release(installed), (2, 32, 4),
            f"CVE-2024-47081: installed requests {installed} is vulnerable",
        )
        self.assertEqual(
            installed, self.pinned_version(),
            "Resolved requests version differs from the manifest pin",
        )


if __name__ == "__main__":
    unittest.main()
