"""Non-mutating network smoke for a deployed ServDesk integration API.

This does NOT install a Paperclip plugin or modify customer tickets.
Use --allow-http only on an isolated trusted LAN or local test server.
"""
import argparse
import json
import os
import re
import ssl
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, HTTPSHandler


class ProbeError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    # Avoid leaking Authorization to another host via HTTP redirects.
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def _base_url(url, allow_http):
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ProbeError("Expected an absolute HTTP(S) ServDesk URL")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ProbeError("Base URL must not include credentials, query or fragment")
    if parts.scheme == "http" and not allow_http:
        raise ProbeError("Unencrypted HTTP requires --allow-http for isolated LAN testing")
    return url.rstrip("/") + "/"


def _get(opener, base_url, path, token=None, timeout=10, expect=200):
    url = urljoin(base_url, path)
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(url, headers=headers, method="GET")
    try:
        with opener.open(request, timeout=timeout) as response:
            status = response.status
            payload = response.read(1024 * 1024)
    except HTTPError as error:
        status = error.code
        payload = b""
    except (URLError, TimeoutError, OSError) as error:
        raise ProbeError("Service connection failed; check URL, TLS, DNS or firewall") from None
    if status != expect:
        raise ProbeError(f"Unexpected HTTP status {status}, expected {expect} on {path}")
    if status != 200:
        return None
    try:
        result = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ProbeError(f"Non-JSON response from {path}") from None
    if not isinstance(result, dict):
        raise ProbeError(f"Invalid JSON document from {path}")
    return result


def probe(base_url, token, *, allow_http=False, timeout=10):
    """Read health, reject anonymous reads, then verify ticket list and detail."""
    if not re.fullmatch(r"sd1_[A-Za-z0-9_-]{43}", token or ""):
        raise ProbeError("Missing or malformed integration token")
    base = _base_url(base_url, allow_http=allow_http)
    opener = build_opener(NoRedirect, HTTPSHandler(context=ssl.create_default_context()))

    health = _get(opener, base, "api/integrations/v1/health/", timeout=timeout)
    if health.get("service") != "servdesk" or health.get("contract") != "integration.v1":
        raise ProbeError("Unexpected ServDesk integration contract")
    if "tickets.read" not in health.get("capabilities", []):
        raise ProbeError("Server does not advertise ticket reading")

    _get(opener, base, "api/integrations/v1/tickets/?limit=1",
         timeout=timeout, expect=401)
    result = _get(opener, base, "api/integrations/v1/tickets/?limit=1",
                  token=token, timeout=timeout)
    if result.get("contract") != "integration.v1" or not isinstance(result.get("items"), list):
        raise ProbeError("Invalid ticket list contract")
    checked_ticket = None
    items = result["items"]
    if items:
        first = items[0]
        ticket_id = first.get("id")
        if type(ticket_id) is not int or ticket_id <= 0:
            raise ProbeError("Invalid ticket identifier")
        detail = _get(opener, base, f"api/integrations/v1/tickets/{ticket_id}/",
                      token=token, timeout=timeout)
        ticket = detail.get("ticket")
        if not isinstance(ticket, dict) or ticket.get("id") != ticket_id:
            raise ProbeError("Ticket detail did not match the list")
        if ticket.get("external_id") != f"servdesk:ticket:{ticket_id}":
            raise ProbeError("Unstable ticket external ID")
        checked_ticket = ticket_id
    return {
        "service": "servdesk",
        "contract": "integration.v1",
        "authenticated_read": True,
        "anonymous_access_denied": True,
        "checked_ticket_id": checked_ticket,
        "ticket_sample_available": bool(items),
        "write_actions_executed": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--token-env", default="SERVICEDESK_INTEGRATION_TOKEN")
    parser.add_argument("--allow-http", action="store_true")
    parser.add_argument("--timeout", type=int, default=10)
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 30:
        parser.error("--timeout must be between 1 and 30 seconds")
    token = os.getenv(args.token_env, "")
    try:
        result = probe(args.base_url, token, allow_http=args.allow_http, timeout=args.timeout)
    except ProbeError as error:
        print(f"ServDesk integration probe failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
