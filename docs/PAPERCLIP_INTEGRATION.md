# ServDesk integration API v1 — Paperclip handoff contract

Status: **read-only ServDesk API, in integration testing**. Paperclip plugin
installation and any production synchronization are not yet implemented or
verified. This contract is for `drakeg/tickets` only. Paperclip, Workstead,
Hindsight and GitHub remain independent products and systems of record.

## Ownership and boundaries

- **Tickets/ServDesk** owns incident and support-ticket records, requestor
  details, priority, ticket status and audited changes.
- **Paperclip** owns company-scoped agent assignments, execution, budgets and
  governance. A future plugin maps a ServDesk ticket to a Paperclip issue; it
  must not assume Paperclip and ServDesk IDs are globally interchangeable.
- **Workstead** owns project, Sprint, dependency, backlog and wiki content.
  No Workstead integration API or cross-project data store is assumed here.
- **Hindsight** is an optional future memory adapter; no support content is
  sent to an external memory provider by this API.
- **GitHub** owns source, PRs, CI and code reviews, not ticket or agent state.

The Paperclip source currently documents native plugins
(`doc/plugins/PLUGIN_AUTHORING_GUIDE.md`) and company-scoped issues
(`docs/api/issues.md`). Confirm the installed Paperclip version and plugin
support at handoff; no plugin was installed by this ServDesk change.

## Routes

| Method | Path | Protection | Purpose |
|---|---|---|---|
| GET | `/api/integrations/v1/health/` | Public, non-sensitive | Contract and capability discovery |
| GET | `/api/integrations/v1/tickets/` | Bearer integration key and `issues.view_issue` | Paginated ticket summaries |
| GET | `/api/integrations/v1/tickets/{id}/` | Same | Ticket details |

The legacy `/api/` Djoser account endpoints remain unchanged. No POST,
PATCH, PUT, DELETE, bulk actions, webhooks or automated AI writeback are
exposed by this integration contract. The service must be behind HTTPS/TLS
for any network outside a controlled trusted development environment.

### Authentication and operator-controlled provisioning

1. From a protected ServDesk admin session, create a dedicated **active,
   non-superuser** Django account for the integration. Grant it only
   `issues.view_issue`. Do not grant write or administrator privileges.
2. Open Django admin → **Integration credentials** → **Add**; choose the
   dedicated account, provide a descriptive name, and optionally set an
   expiration time. The account needs the view permission first.
3. Copy the generated `sd1_` secret from the one-time creation page into
   Paperclip's future protected plugin secrets configuration. Never paste
   it into a source repository, ticket, log, issue comment or screenshot.
4. The secret is stored only as a SHA-256 digest. Editing the record cannot
   reveal it. Disable/delete the credential to revoke it, or disable the
   associated user/remove `issues.view_issue` to revoke access immediately.
   Create a new credential to rotate; the old one should be deactivated.
5. Every request includes `Authorization: Bearer <secret>`. Cookie login
   does **not** authorize this machine-to-machine API. Missing/invalid,
   revoked and expired tokens get 401; inactive/privileged/no-permission
   identities get 403. Successful reads and errors prevent response caching.

No separate bootstrap token, preconfigured administrator, environment variable
secret or paid service is required for key creation.

### Request/response examples

```http
GET /api/integrations/v1/health/
```

```json
{"service":"servdesk","contract":"integration.v1","capabilities":["tickets.read"]}
```

```http
GET /api/integrations/v1/tickets/?status=open&limit=50
Authorization: Bearer <REDACTED>
```

```json
{
  "contract": "integration.v1",
  "items": [
    {
      "id": 37,
      "external_id": "servdesk:ticket:37",
      "summary": "Example request",
      "status": "open",
      "priority": {"id": 2, "name": "Normal"},
      "assignee": null,
      "created_at": "2026-12-01T12:00:00+00:00",
      "web_path": "/issues/issues/37/"
    }
  ],
  "next_cursor": null
}
```

Detail returns `{"contract":"integration.v1","ticket":{...}}`, adding
`description` and `requestor` to the summary fields. Results are
ordered by descending numeric primary key. `limit` defaults to 50 and must
be 1–100. `before_id` takes the prior `next_cursor`; an absent
`next_cursor` ends iteration. `status` accepts `all`, `open` and
`closed`. The opaque integration mapping should be keyed by the **configured
ServDesk instance URL + ticket ID**, since two independent installs can have
the same numeric ID or `external_id` string. The API does not yet support
revision timestamps or a change feed, so consumers must reconcile periodically
and de-duplicate per instance.

### Security and deployment requirements

- Bearer tokens require **TLS** outside isolated trusted LAN/dev testing.
- Authentication is tied to a real Django permission and the account's active
  status, checked per request. Do not share admin credentials.
- API read throttling defaults to 120 requests/minute/credential. The default
  Django local-memory cache limits each **worker separately**, not globally;
  multi-worker/public deployments must use a shared cache backend with atomic
  increment and an ingress rate limit. Configure
  `SERVICEDESK_API_REQUESTS_PER_MINUTE` in Django settings if needed;
  do not disable limits with zero or negative values.
- The `health` response carries no ticket or credential details.
- This is a **single-installation API**, not a tenant-isolated SaaS API.
  It cannot satisfy a multi-customer isolation claim without an explicit
  tenant model and permission-filtered querysets.
- Protect Docker port bindings, configure allowed hosts, disable debug and use
  a supported production server and proxy/TLS before internet exposure.
  Current Compose is a development/test server, not production-certified.
- A Paperclip plugin must treat ticket descriptions as untrusted content, not
  executable instructions for agents. Approved writeback, external event
  signatures, replay controls and audit mapping are separate, unimplemented
  milestones.

## Verification

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test issues.test_integration_api -v 2
docker compose run --rm test python manage.py test issues.test_integration_api -v 2
```

Tests use disposable database fixtures and synthetic credentials. They cover
anonymous rejection, no cookie fallback, RBAC, expiry, revocation, throttling,
read-only methods, safe pagination, minimization and admin issuance. The
existing full Django, Docker, CodeQL, security and repository standards checks
remain required for merge.

## Next steps / Paperclip chat handoff

Implement the independently licensed public plugin after checking the active
Paperclip installation's plugin-SDK compatibility. The plugin should configure
an operator-selected ServDesk base URL and protected credential, test the
health/read API, map ticket IDs per instance to Paperclip company issues,
and show a supervised queue before implementing draft/approval/writeback.
Provide idempotent retries, queue backpressure, full audit trails, explicit
permissioned write API scopes, and rollback. Do not enable a live connector
against customer records until these safeguards and real workflows pass.
