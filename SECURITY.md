# Security Policy

## Supported versions

ServDesk has not yet published a versioned stable release. The current
`master` branch is the development line receiving security fixes. No older
versions are promised ongoing support. Once releases are published, supported
versions will be documented here and in `RELEASES.md`.

## Reporting vulnerabilities

Please use [GitHub's private vulnerability reporting](https://github.com/drakeg/tickets/security/advisories/new)
when enabled, or contact the repository maintainer privately using GitHub's
profile contact information. Do not disclose exploit details in a public issue.

Never include production credentials, tokens, personal data, or customer records
in reports. Include reproduction steps, affected revision, and impact with
redacted examples. The maintainer will triage and coordinate disclosure; no
response-time SLA is currently promised.

## Deployment note

Docker Compose defaults to a development Django server and SQLite. It is not
a hardened public production deployment. Use trusted LAN access only for
development; before internet exposure, set `DJANGO_DEBUG=false`, configure a
unique secret and allowed hosts, TLS/reverse proxy, backups, and a supported
production WSGI/ASGI server.


## CVE-2025-61783 / Djoser transitive dependency

ServDesk uses native Django login and does not enable social OAuth, but
`djoser==2.3.5` **requires** `social-auth-app-django>=5.0.0,<8.0.0` as a
transitive dependency. Removing only the direct requirement does **not**
remove the package from the runtime image. Therefore `requirements.txt`
must enforce `social-auth-app-django>=5.6.0` (the first patched release for
GHSA-wv4w-6qv2-qqfg). CI checks the actually installed distribution in
Python 3.12 and the Docker image's Python 3.15 environment, and checks
that no social OAuth Django app/backend has been enabled. Future OAuth
integration needs an explicit provider/email-association security review.

To remediate existing installations, rebuild and redeploy from current
requirements and check the installed distribution, not merely the manifest.
A historical scanner issue referencing 5.4.3/Python 3.9 does not establish
that a current 3.12/3.15 deployment is vulnerable.

## CVE-2024-47081 / Requests .netrc credential exposure

A historical Mend scan identified `requests==2.32.0` in Python 3.9.
Versions before `2.32.4` may disclose .netrc credentials through specially
crafted URLs (GHSA-9hjg-9r4m-mvj7). ServDesk currently pins
`requests==2.34.2`, above the fixed version. The security regression suite
checks both the exact manifest pin and the installed distribution (including
agreement between the two) under Python 3.12 and the Python 3.15 Docker image.
Keep `pip check` enabled to detect inconsistent resolved dependencies.

Previously built images are not changed by Git commits. Rebuild and redeploy
running services, then inspect installed versions before closing any
deployment-specific alert. No `trust_env=False` workaround is needed with a
patched library.
