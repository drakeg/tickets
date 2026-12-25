# ServDesk integration API v1 — Paperclip handoff contract

Status: **read-only ticket API plus opt-in, human-reviewed status proposals**. Paperclip plugin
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
| GET | `/api/integrations/v1/events/` | Same | Audited ticket change cursor |
| POST | `/api/integrations/v1/proposals/` | Bearer credential with `can_propose` and `issues.add_integrationproposal` | Submit status suggestion, **never** update ticket |
| GET | `/api/integrations/v1/proposals/{id}/` | Same credential as submitter | Check pending/approved/rejected outcome |

The legacy `/api/` Djoser account endpoints remain unchanged. The POST
endpoint is **proposal creation only**; it has no ticket mutation authority.
No direct ticket PATCH/PUT/DELETE, bulk actions, webhooks or automatic AI
writeback are exposed by this integration contract. The service must be behind HTTPS/TLS
for any network outside a controlled trusted development environment.

### Authentication and operator-controlled provisioning

1. From a protected ServDesk admin session, create a dedicated **active,
   non-superuser** Django account for the integration. Grant it only
   `issues.view_issue`. Do not grant write or administrator privileges.
2. Open Django admin → **Integration credentials** → **Add**; choose the
   dedicated account, provide a descriptive name, and optionally set an
   expiration time. The account needs the view permission first.
3. To allow drafting reviewable suggestions, separately grant the service
   account `issues.add_integrationproposal` and enable `can_propose` on the
   credential. Both are required. This setting defaults **off**. Do not
   grant the account `issues.change_issue`.
4. Copy the generated `sd1_` secret from the one-time creation page into
   Paperclip's future protected plugin secrets configuration. Never paste
   it into a source repository, ticket, log, issue comment or screenshot.
5. The secret is stored only as a SHA-256 digest. Editing the record cannot
   reveal it. Disable/delete the credential to revoke it, or disable the
   associated user/remove `issues.view_issue` to revoke access immediately.
   Create a new credential to rotate; the old one should be deactivated.
6. Every request includes `Authorization: Bearer <secret>`. Cookie login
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
{"service":"servdesk","contract":"integration.v1","capabilities":["tickets.read","tickets.propose"]}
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

### Human-reviewed status proposals

A plugin with an explicitly authorized proposal credential may submit:

```http
POST /api/integrations/v1/proposals/
Content-Type: application/json
Authorization: Bearer <REDACTED>
```

```json
{
  "ticket_id": 37,
  "external_ref": "paperclip-company-uuid:issue-uuid",
  "action": "close",
  "rationale": "Investigation completed; recommend closure for operator review."
}
```

The response is `201` for a new suggestion or `200` for the same repeated
payload, with `{"contract":"integration.v1","proposal":{"id":12,
"external_ref":"...","ticket_id":37,"action":"close",
"status":"pending","created_at":"...","reviewed_at":null}}`.
The `external_ref` must be a stable alphanumeric/dash/colon/dot/underscore
key (1–128 characters) unique per connector credential. Reusing the same
key for different content returns `409 idempotency_conflict`, never silent
overwrite. Unknown tickets return `404`; malformed payloads return `400`.
No other request fields are accepted. The proposal rationale is *untrusted
text* that must not be executed, treated as instructions, or used for direct
changes. A GET on `/proposals/{id}/` returns only proposals belonging to
that same credential, for reconciliation after temporary disconnects.

Human reviewers use Django admin → **Integration proposals** and select
**Approve** or **Reject**. Only active staff users with `issues.view_issue`,
`issues.change_issue`, and `issues.change_integrationproposal` may approve
or reject. Approval runs the existing audited ticket status service, with
the human reviewer recorded as actor. Rejection leaves the ticket unchanged.
Both are idempotent: a decided proposal cannot be executed again; status
transitions already in the requested state do not create a duplicate audit
event. The account's `can_propose` flag and user grant can be revoked
independently, without disabling read access.

**Limitations:** Only `close` or `reopen` suggestions are implemented. No
agent-generated edits to descriptions, priority, assignment or KB content.
There is no generic approval queue exposed to Paperclip; the ServDesk
administrator remains the reviewer. Explicit review by a person is required.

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
  executable instructions for agents. Automatic/unsupervised writeback, external event signatures and
  enterprise multi-tenant isolation are not implemented. Human-reviewed status
  changes do use the existing audit service.

The incremental audit feed is documented in [INTEGRATION_EVENTS.md](INTEGRATION_EVENTS.md); it does not yet cover creation or deletion.

## Verification

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test issues.test_integration_api issues.test_integration_proposals -v 2
docker compose run --rm test python manage.py test issues.test_integration_api issues.test_integration_proposals -v 2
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

## Operator connection probe — safe runtime handoff

Use the standalone probe to verify a **running** ServDesk integration before
attempting to connect a Paperclip plugin. The probe makes **only GET requests**:
public health, an intentionally anonymous ticket-list request (expects 401),
an authorized ticket list (one record maximum) and, when available, an
authorized detail fetch. It does not create proposals, tickets, approvals or
updates. It prints sanitized JSON with no secret values or customer ticket
content. Configure the bearer secret in a temporary environment variable
for the command; never paste it into a committed script or shell history.

```bash
# Using an already available secret in the calling environment:
python scripts/servdesk_integration_probe.py \
  --base-url https://servdesk.example.com/

# Trusted local-only HTTP must be explicitly enabled:
python scripts/servdesk_integration_probe.py \
  --base-url http://localhost:8000/ --allow-http
```

The optional `--token-env` selects the process environment variable
(default `SERVICEDESK_INTEGRATION_TOKEN`). `--timeout` accepts 1–30 seconds.
HTTP redirects are **not followed**, avoiding bearer credential leakage to a
different host. Unencrypted HTTP without `--allow-http`, invalid credentials,
unexpected schema, bad TLS and unauthorized reads cause nonzero exit codes.
The operator may set the secret in Paperclip's protected plugin settings later;
the CLI variable is only a local test input, not a product bootstrap mechanism.
The probe requires Python 3.12+ and the standard library, not paid services.

An empty ticket list is a successful connection with
`"ticket_sample_available": false`; this does not establish ticket-detail
behavior until a synthetic ticket exists. The real-network test suite creates
a temporary Django LiveServer and synthetic ticket/key to prove both
anonymous rejection and authenticated read in CI and the Docker test image.


### Incremental discovery of newly created tickets

In addition to the historical descending list with `before_id`, the ticket
list now supports **ascending creation-ID discovery** using
`GET /api/integrations/v1/tickets/?after_id=0&limit=50&status=all`.
Supply `after_id` (exclusive) to return ticket IDs strictly greater than the
last processed ID, sorted ascending; the response includes a persistent
`next_cursor` containing the last returned ID, or the caller's previous
cursor when empty, and a boolean `has_more`. Persist the returned cursor
**after** successfully processing the page, including the final page; poll
again with that cursor to find new tickets without scanning the entire queue.

`after_id` and `before_id` cannot be supplied together (HTTP 400).
The original descending queue contract remains intact, including its
`next_cursor: null` at the end. Both modes include `has_more`.

**Connector integration recipe:** use `after_id=0&status=all` to discover
all current tickets and then poll new IDs; process the separate audited
`/events/` feed for status/assignment/priority transitions. Use a stable
instance-specific ticket key, persist both independent cursors, and
deduplicate retries. The connector should periodically reconcile against
the descending full ticket list because deleted tickets and non-audited
external writes are not represented in the event feed. Filtering creation
discovery by `status=open` can miss tickets created and closed between polls;
use `status=all` for reliable discovery. Ticket creation is not a direct
notification; polling latency applies.


### Proposal state freshness and replay protection

Each new `POST /api/integrations/v1/proposals/` records the ticket's current
open/closed state **and** latest ticket-audit event ID within a transaction.
A human approval rechecks both against the latest committed ticket under a
database lock. If the ticket's state or audit version changed since the
proposal was created, the suggestion becomes terminal `"stale"`, and **no
ticket update occurs**. This includes a close/reopen sequence that returns
to the original status. The reviewer and review time are retained for
accountability. A stale suggestion cannot be reapproved; the Paperclip
agent should fetch current ticket detail and submit a **new external_ref**
after reconsidering the new context.

Preexisting pending proposals from before this schema change have no
trustworthy snapshot. Approval invalidates them as `stale` rather than
assuming the ticket is unchanged. They may still be rejected without
modifying the ticket. Duplicate submissions with the same idempotency
key preserve the original snapshot and never refresh their authority.


## Reviewer workspace (human operator interface)

Authorized delegated staff can review and act on agent suggestions at
`/issues/reviews/` using the normal ServDesk interface. A **Agent reviews**
navigation link appears only for staff with review permissions. The queue
shows the source connector, original Paperclip reference, linked ticket,
current ticket status/priority, suggested action, complete rationale, and
creation time. Filter to pending, approved, rejected, stale, or all; records
are paginated 20 per page.

Review requires an authenticated active **staff user** with
`issues.view_issue`, `issues.change_issue` and
`issues.change_integrationproposal`. There are no default credentials.
Only an explicit CSRF-protected POST can approve or reject. Approval uses
the existing transactional audited status service and checks the proposal's
stored ticket-state/audit preconditions; stale proposals produce **no**
ticket update. Rejection leaves the ticket unchanged. A repeat POST cannot
apply a second transition. Unauthorized users receive 403, anonymous
users redirect to login, and Bearer integration keys alone cannot access
the review UI.

The integration API remains read-only except for **creating suggestions**;
the decision endpoints accept only Django session authentication with CSRF.
There is still no native Paperclip plugin or production deployment claim.


## Independent plugin implementation

The separate public [Paperclip ServDesk connector](https://github.com/drakeg/paperclip-servdesk)
implements the official Paperclip SDK manifest, a worker with protected
secret-reference support and a manually initiated read-only connection test
(plugin PR #1), plus a bounded ticket preview in Paperclip UI (plugin PR #3).
Each passed its respective Node 24 TypeScript/Vitest/build CI. This is NOT
an installed production plugin or an agent issue sync. Current ServDesk
remains the source of truth and does not change the Paperclip core code.

The existing Paperclip deployment will be configured by the user in the
separate Paperclip chat **after** the independently tested plugin demonstrates
idempotent issue linking, customer/instance scoping, human-approved proposal
round trips, release compatibility and rollback instructions.
