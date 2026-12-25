# ServDesk incremental ticket change feed (integration.v1)

The Paperclip connector can use this read-only event endpoint to pick up audited status, assignment, and priority changes without re-fetching every ticket on each cycle.

GET /api/integrations/v1/events/?after_id=0&limit=50
Authorization: Bearer <REDACTED>

The response contains `contract`, `events`, `next_cursor`, and `has_more`.
Events have `event_id`, `type` ("ticket.updated"), `ticket_id`,
`occurred_at`, `before` and `after` fields, drawn from saved
`IssueChange` audit snapshots. Actor names are intentionally excluded.

**Cursor contract:** Events are sorted ascending by `IssueChange.pk`.
`after_id` is exclusive and defaults to zero. `limit` is 1–100.
Persist `next_cursor` after safely processing a page; if `has_more` is
true, request again immediately. With an empty page, the cursor remains
unchanged. Consumers should deduplicate by (ServDesk instance URL, event ID)
and tolerate retries.

**Important limitations:** Ticket creation does not currently emit an
`IssueChange` row. New ticket IDs can instead be polled efficiently through
`GET /api/integrations/v1/tickets/?after_id=<last-seen-id>&status=all`, which
returns ascending creation IDs and a persistent cursor. Deletions may cascade
away with history. This is NOT a full CDC stream. A plugin must use both the
new-ticket discovery cursor and the audited event cursor, plus periodic
full-list reconciliation to detect removals and unaudited changes. IDs are unique
only within one ServDesk installation. No tenant-scoped isolation is claimed.

Only a valid integration Bearer credential bound to an active account with
`issues.view_issue` may read events. The same throttling and no-store rules
apply as for ticket list/detail. Events cannot be submitted or approved via
this endpoint.

Tests run with synthetic fixtures. Do not install a live Paperclip connector
or declare delivery guarantees until the independent plugin demonstrates
deduplication, replay and error recovery against compatible installations.
