# Product backlog

Updated: 2026-11-21. Product: ServDesk (`drakeg/tickets`).

## Product goal

Give a small support team one reliable place to triage tickets, track projects
and assets, and publish reusable solutions. Deliver ticket handling first, then
improve adjacent workflows under the same authentication and quality standards.

## Prioritization and estimates

P1 = next delivery, P2 = subsequent release, P3 = exploratory. Points are relative
complexity estimates (1, 2, 3, 5, 8), not elapsed days. Split items larger than 8.
Order within a priority reflects value, risk, and dependencies. Estimates are
provisional until refinement; no measured velocity or delivery dates are assumed.

| ID | Priority | User story / outcome | Points | Sprint | State | Dependency |
|---|---|---|---:|---|---|---|
| KB-003 | P1 | As a technician, turn a recurring ticket and tested solution into a linked article without retyping details | 5 | 15 addition | Done (#209) | User request; source-ticket permissions |
| RBAC-001 | P1 | As an administrator, provision named team roles with safe repeatable defaults | 3 | 15 | Done (#209) | User role requirements; docs/ROLES.md |
| RBAC-002A | P1 | Enforce inventory routes, dashboard/nav visibility and permission-filtered global search | 5 | 16A | Done (#210) | RBAC-001 merged |
| RBAC-002B | P1 | Enforce ticket routes, writes, dashboard counts and navigation | 5 | 16B | Done (#211) | RBAC-002A merged |
| RBAC-002C | P1 | Enforce project/article routes, management grants, dashboard and navigation | 5 | 16C | Done (#212) | RBAC-002B merged |
| RBAC-002 | P1 | As an administrator, enforce team access across app routes, search, dashboards and navigation | 8 | 16A–C | Done (#210–#212) | RBAC-001; current permission-gap inventory |
| RBAC-003 | P1 | As an administrator, verify membership changes, revocation and multi-role access | 5 | 17 | Done (#213) | RBAC-002 merged |
| A11Y-002 | P1 | As an auditor, verify decorative action icons without unresolved text-contrast checks | 1 | Urgent repair follow-up | Done (#205) | Exact workbench incomplete nodes reproduced |
| A11Y-001 | P1 | As a reader, see muted text and outline controls with sufficient contrast | 1 | Urgent repair | Done (#204) | User audit color-contrast |
| UI-004 | P1 | As an administrator, use consistent workspace branding and correct model labels | 2 | Admin polish | Done (#208) | User feedback |
| UI-003 | P1 | As a user, navigate and find create actions on desktop/mobile with readable dashboard styling | 5 | Urgent repair | Done (#199) | User-reported blocker |
| TKT-001 | P1 | As an agent, reach every ticket in stable newest-first pages | 3 | 6 | Done (#196) | #195 merged |
| TKT-002 | P1 | As an agent, filter queues by status and search requester, assignee, priority and text | 3 | 6/22B | Done (#196, #230) | TKT-001 |
| TKT-003 | P1 | As an agent, open closed tickets from navigation | 1 | 6 | Done (#196) | TKT-002 |
| TKT-009 | P1 | As an agent, scan ticket summary, priority, assignee and status directly from the queue without fake controls | 3 | 23A | Done (#232) | Existing queue and search routes |
| TKT-010 | P1 | As an agent, filter ticket queues by priority alongside status and search | 3 | 23B | Done (#233) | TKT-009 and configured priorities |
| TKT-011 | P1 | As an agent, filter queues by assigned staff or unassigned while preserving role scope | 3 | 23C | Done (#234) | TKT-010 and assigned user records |
| TKT-012 | P1 | As an authorized reader, export current filtered ticket queue to safe CSV for reporting | 3 | 24A | Done (#235) | TKT-010/011 and permissioned queues |
| TKT-013 | P1 | As an agent, order queue and CSV consistently by newest or oldest ticket | 2 | 24B | Done (#236) | TKT-012 CSV and queue filters |
| TKT-014 | P1 | As an authorized agent, close/reopen a ticket from a queue row with an audited POST | 3 | 25A | Done (#237) | TKT-005/007 and queue actions |
| TKT-015 | P2 | As an authorized auditor, download ticket-specific audit history without exposing other tickets | 3 | 25B | Done (#238) | TKT-007/008 and history permission gate |
| TKT-016 | P1 | As an authorized agent, claim an unassigned open ticket without overwriting another agent's ownership | 3 | 26A | Done (#239) | TKT-007 audit and queue actions |
| TKT-017 | P1 | As an assigned agent, release my own open ticket to unassigned without taking other agents' tickets | 3 | 26B | Done (#240) | TKT-016 and audit history |
| TKT-018 | P1 | As an agent, claim or release an open ticket directly from its detail page with correct permissions | 2 | 26C | Done (#241) | TKT-016/017 |
| TKT-019 | P1 | As an agent, find aging open tickets using defined thresholds, search and CSV | 3 | 27A | Done (#242) | TKT-010–013 filters and export |
| DASH-001 | P1 | As an agent, see and drill into aging open tickets from the dashboard | 2 | 27B | Done (#243) | TKT-019 |
| DASH-002 | P1 | As an agent, quickly find unassigned open requests from the dashboard | 2 | 27C | Done (#244) | TKT-016 claim workflow |
| DASH-003 | P1 | As an agent, see my own aging open tickets and drill directly into that filtered queue | 2 | 28A | Done (#246) | TKT-019 age filter and my queue |
| TKT-020 | P1 | As an authorized agent, close or reopen a ticket from its detail page with audited actions | 2 | 28B | Done (#247) | TKT-014 status route and audit |
| TKT-021 | P1 | As a help-desk reader, locate a ticket by its exact numeric identifier without changing role restrictions | 2 | 28C | Done (#248) | TKT-002 search and ticket permission gate |
| TKT-022 | P1 | As a help-desk reader, reset ticket queue filters without losing my queue scope | 2 | 28D | Done (#249) | TKT-010–013 filters |
| TKT-004 | P1 | As a maintainer, find priorities, acceptance criteria, and sprint evidence in the repo | 2 | 6 | Done (#196) | None |
| TKT-005 | P1 | As an authorized agent, close/reopen a ticket using protected POST actions | 5 | 7 | Done (#197) | Explicit issues.change_issue permission |
| TKT-006 | P1 | As an authorized agent, change assignment and priority | 5 | 7 | Done (#197) | TKT-005 permission policy |
| TKT-007 | P2 | As a reviewer, see who changed status/assignment and when | 5 | 8 | Done (#198) | TKT-005/006 merged; additive migration |
| TKT-008 | P2 | As an operator, cover admin/bulk change paths and define audit retention | 5 | 18A–B | Admin audit merged (#215); audited bulk status merged (#217); retention pending | TKT-007; retention and delete policy |
| KB-001 | P2 | As a reader, search and page through all knowledge articles | 3 | 9 | Done (#200) | Existing search workflow |
| KB-002 | P2 | As an authorized author/staff member, edit articles with explicit model grants | 5 | 16C | Done (#212) | change_article plus author/staff eligibility |
| DATA-001 | P2 | As a maintainer, safely migrate requestor strings to user relations | 8 | Unscheduled | Needs discovery | Mapping/deleted-user policy |
| CMDB-003 | P2 | As an operator, browse and search every system using its name, cluster, vendor and OS | 3 | 14/22A | Done (#207, #229) | CMDB-002 merged |
| CMDB-002 | P2 | As an operator, complete system creation with clear setup guidance and useful saved details | 3 | 13 | Done (#206) | Existing inventory workflow |
| CMDB-001 | P2 | As an operator, validate asset identifiers and required fields | 5 | 20A–21B | Done (#222–#224, #227–#228); historical import review remains separate | Historical records remain unchanged |
| PRJ-001 | P2 | As a project owner, receive a redirect after valid creation and useful detail feedback | 3 | 10 | Done (#201) | Workflow audit complete |
| PRJ-002 | P2 | As a project owner, choose dates with native controls and reject reversed schedules | 3 | 11 | Done (#202) | PRJ-001 merged |
| PRJ-003 | P2 | As a project reader, reach every project and search result while keeping assignment scope | 3 | 12 | Done (#203) | PRJ-001/002 merged |
| UI-001 | P2 | As a maintainer, remove remaining tracked OS artifacts | 1 | 5 carryover | Done (#214) | Merged deletion of tracked generated files |
| UI-002 | P2 | As a user, use date inputs without obsolete runtime assets | 5 | 5 carryover | Needs discovery | Date parsing/browser audit |
| OPS-001 | P2 | As an operator, follow tested backup/restore and production setup instructions | 5 | Unscheduled | Needs refinement | Deployment/storage choices |
| API-001 | P1 | As an integration developer, use scoped authenticated ticket endpoints | 8 | PCL-B1 | Read-only token API merged (#261); reviewed status proposals B2 in review; direct writeback not exposed | Access, rate-limit, customer boundaries |

## Definition of ready

Before implementation: identify the user outcome, measurable acceptance criteria,
permission boundaries, dependencies, estimate, test approach, and migration needs.
Refine ambiguous policies before implementing writes. Keep future work provisional.

## Backlog maintenance

At sprint planning, select a coherent goal and a realistic point budget based on
actual capacity. During delivery, move items through Ready → In progress → In
review → Done; Blocked records a reason and next action. Done means merged with
passing checks, not merely implemented. Reference PRs in sprint evidence. New
security/build defects take priority and displace named scope explicitly.

## Developer productivity

| ID | Priority | Outcome | Sprint | State |
|---|---|---|---|---|
| OPS-003 | P2 | Reuse pip package downloads between local Docker image builds | 22C | Done (#231) |

## Standards and commercialization workstream

| ID | Priority | Outcome | Sprint | State |
|---|---|---|---|---|
| STD-001 | P1 | Verify stack, add true README badges, agent and release guidance, remove inaccurate security placeholders | 19A | Done (#218) |
| OPS-002 | P1 | Document configurable LAN host access without risking existing SQLite data | 19A | Done (#218); LAN HTTP checked |
| SMB-001 | P1 | Demonstrate ticket/asset/project/knowledge workflows for a 2–10 agent pilot; interview operators | 19B | Automated demo in review; customer discovery remains unvalidated |
| OPS-001 | P2 | Safe SQLite backup and isolated Django schema/ORM recovery checks | 19B/29A–B | Snapshot utility done (#219); HTTP anonymous smoke merged (#252); authenticated synthetic restore merged (#256); Python 3.15 Docker rehearsal in review; external browser and live-service DR pending |
| STD-002 | P2 | Release-readiness gate, badge drift validation, repeatable demo smoke test | 19B | Badge validation done (#218); demo smoke in review |

Commercialization hypothesis: independent IT support providers and small internal
help desks need affordable ticket triage, asset lookup and reusable solutions.
Hypothetical pilot: one tenant, 2–10 agents; validate workflows and purchasing
criteria with actual operators before setting price or claiming demand.


## Security maintenance — CVE-2025-61783

| ID | Priority | Outcome | State |
|---|---|---|---|
| SEC-121 | P1 | Enforce patched social-auth-app-django floor for Djoser transitive dependency; verify resolved versions in CI and Docker; rebuild deployed images; reconcile #121 after passing checks | In review |

## CVE-2024-47081 security follow-up

| ID | Priority | Outcome | State |
|---|---|---|---|
| SEC-120 | P1 | Protect the patched exact requests pin with installed-version regression tests in CI and Docker; reconcile historical Mend #120 after validation and deployment inventory | In review |

## Paperclip integration — planned standalone plugin (issue #258)

This work is intended for the **existing Paperclip installation**, but installing
or modifying that installation is explicitly deferred to the separate Paperclip
chat after a tested plugin release is available. The ServDesk API work belongs
in this repository; the plugin should be an independent public repository,
provisionally `drakeg/paperclip-servdesk`, after verifying official SDK and
installed-version compatibility. Do not treat the proposal as already deployed.

| ID | Priority | User outcome | Points | State | Dependency |
|---|---|---|---:|---|---|
| PCL-001 | P1 | Confirm Paperclip's actual installed version, SDK/plugin extension contract, event model, license and secure connection architecture | 3 | Ready for discovery | #258; official SDK, existing install compatibility |
| PCL-002 | P1 | Expose versioned, scoped, authenticated ticket list/detail and permitted write endpoints with RBAC, audit and rate limits | 8 | Read-only API (#261), supervised proposals (#262) and stale protection (#266) merged; human review workspace B7 in review | PCL-001; API-001 policy and service boundaries |
| PCL-003 | P1 | Package independent open-source Paperclip plugin with manifest, connection UI, secret handling, health checks, Docker and CI | 5 | Plugin repo created (drakeg/paperclip-servdesk); native SDK + read-only preview CI passed (#1, #3); live install/packaging pending | PCL-001; compatibility and isolated install |
| PCL-004 | P1 | Import/link tickets to Paperclip tasks with stable external IDs, idempotency, agent routing and reconnect/replay safety | 5 | ServDesk cursor API merged (#264, #265); plugin manual preview merged (#3); durable linking still planned | PCL-002 and PCL-003 |
| PCL-005 | P1 | Return AI-generated draft solutions and audited status suggestions only through explicit human approval | 5 | Server-side human-reviewed proposals merged (#262); real HTTP probe merged (#263); stale-proposal safety merged (#266); staffed review workspace merged (#267); native plugin workflow planned | PCL-004; permission-scoped writeback |
| PCL-006 | P1 | Verify synthetic end-to-end integration, negative permissions, duplicate protection, install/upgrade/rollback runbook and release handoff | 5 | Planned | PCL-005; test environments, supported versions |

**MVP exit gate:** tested connection to a compatible Paperclip instance;
a synthetic ServDesk ticket appears once as a linked Paperclip task; an
authorized agent can draft a proposed resolution; an operator can approve or
reject the proposal; only approved writes reach ServDesk with an audit record.
Retries do not duplicate tickets or loop indefinitely. Unauthorized or
cross-customer actions are rejected. Publish an installable versioned plugin
with documentation and a clear handoff for the separate Paperclip chat.

**Commercialization:** SMB internal help desks and small MSPs (2–10 agents).
Keep a free self-hostable community path and evaluate a paid managed/support
offering only after measuring real operator setup time, throughput, review
effort and willingness to pay. No demand, revenue or pilot is assumed.
