# Vengreet — Architecture (Phase 1 baseline + plan)

Modular monolith (FastAPI) + Celery workers (Phase 4+). Postgres is the source of truth; Redis for queues/rate limits.
Layers: `api` -> `services` -> `repositories/models`. Agents (Phase 4) call services only through an explicit tool registry.

## Tenancy
Every business table carries `org_id`. `tenant_org_id()` pins non-super-admins to their own org regardless of query params.
Cross-tenant object lookups return **404** (not 403) so existence is not leaked. Tested in `tests/test_rbac_and_tenancy.py`.
Planned hardening (Phase 8): Postgres Row-Level Security as defense-in-depth.

## ERD (implemented = solid; planned = later phases)
```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USERS : has
  USERS ||--o{ REFRESH_TOKENS : owns
  ORGANIZATIONS ||--o{ AUDIT_LOGS : chain
  ORGANIZATIONS ||--o{ VENDORS : "planned P2"
  VENDORS ||--o{ VENDOR_DOCUMENTS : "planned P2"
  VENDORS ||--o{ VENDOR_SERVICE_AREAS : "planned P2"
  ORGANIZATIONS ||--o{ WORK_ORDERS : "planned P3"
  WORK_ORDERS ||--o{ QUOTES : "planned P3"
  WORK_ORDERS ||--o{ ASSIGNMENTS : "planned P3"
  ASSIGNMENTS ||--o{ INSPECTIONS : "planned P5"
  WORK_ORDERS ||--o{ INVOICES : "planned P6"
  ORGANIZATIONS ||--o{ APPROVAL_REQUESTS : "planned P4"
  ORGANIZATIONS ||--o{ AGENT_RUNS : "planned P4"
```

## Audit log
Append-only, SHA-256 hash chain per org (`prev_hash` + canonical row). ORM blocks UPDATE/DELETE; `/audit-logs/verify`
detects tampering (tested by editing rows via raw SQL). Phase 8: add Postgres trigger + restricted DB role to enforce at DB level.

## Auth
bcrypt; 15-min JWT access tokens; opaque refresh tokens stored as SHA-256 hashes, rotated on every use, family revoked on
reuse; lockout after 5 failures; per-IP+email rate limit (in-memory now, Redis later); constant-time-ish unknown-user path.

## Agent tool-permission matrix (design; implemented in Phase 4)
| Agent | May read | May write (via services) | Never |
|---|---|---|---|
| Acquisition | vendor leads, campaigns | draft outreach (needs consent check) | scrape, contact without consent |
| Onboarding | vendor docs | doc extraction results, status -> Under Review | set `Verified` (needs verification evidence/human) |
| Vendor Intelligence | performance data | scores + explanations | suspend/terminate |
| Work Order Analysis | work orders | normalized fields, status transitions | assign, price |
| Matching | vendors, WOs | recommendations, assignment within policy | override compliance hard-gate |
| Negotiation | quotes, price rules | counteroffers inside limits | exceed authority; any commitment is deterministic code + approval |
| Communication | templates, contacts | send via adapters (respect opt-out/limits) | send untemplated financial/legal text |
| Monitoring | jobs | reminders, escalations | reassign without policy |
| Inspection | evidence | AI findings (observed/suspected/missing/unverifiable) | final reject/approve without policy |
| Finance | invoices | reconciliation results | initiate payments |
| Compliance | versioned policies (RAG) | cited answers | invent requirements |
| Disputes | records | case summary, options | resolve consequentially |
Untrusted input (emails, docs, vendor messages) is data, never instructions.

## API contract
Versioned under `/api/v1`; OpenAPI at `/api/docs`. Phase 1: auth, organizations, users, audit-logs.

## Vendor messaging (implemented)
Tables: `vendors`, `vendor_documents`, `vendor_events`, `messages`, `monitor_alerts` (all carry `org_id`; migration 0002).
- One thread per vendor. Outbound goes through a channel adapter (`services/messaging.py`): `portal` (in-app), `smtp`
  (when `SMTP_HOST` is set), `twilio` (when Twilio credentials and sender number are configured), or `console` (dev only;
  logs, sends nothing). **In production an unconfigured channel records the message as `failed`** rather than pretending
  it was delivered.
- Guardrails (deterministic): vendor opt-out per channel (a `STOP` reply sets it), per-vendor daily cap (429),
  terminated/deleted vendors not contactable, subject lines reject CR/LF (header injection).
- Inbound (portal post or provider webhook) is stored as data and never interpreted. The generic JSON webhook uses a shared
  secret and exact org/vendor matching. Twilio SMS uses a signed form callback, `MessageSid` deduplication, and optional
  `org_slug` routing; without `org_slug`, the sender must match exactly one vendor across the database.
- Message bodies are not copied into the audit log (only ids/channel/provider).
- Vendor role: `portal:use` only; every portal query is pinned to the vendor whose `portal_user_id` is the caller.

## Vendor monitoring (implemented)
- `scorecard()`: weighted average of responsiveness (25%), on-time (35%), quality (25%), compliance docs (15%) over a 90-day
  window, minus 5/complaint (cap 20). Components with fewer than 3 observations are excluded; no data => `insufficient_data`.
  Every score carries `reasons` in plain language. Thresholds: >=80 healthy, >=60 watch, else at_risk.
- Alert rules: `doc_expired` (critical), `doc_expiring` (warning, 30d), `no_response` (warning), `low_health` (critical; needs
  >=2 scored components), `inactive` (info, 60d). Alerts are deduplicated by key, auto-resolve when the condition clears, and
  are audited (actor_type=system). Only `active` vendors are monitored.
- `remind-vendor` sends a **fixed template** (no free text) tied to the alert. Monitoring never suspends or reassigns; people do.
- Performance events (`job_on_time`, `quality_fail`, ...) are recorded manually via API until work orders/inspections
  (Phases 3/5) emit them.

## Dispatch agent (implemented; migration 0003)
Tables: `tasks`, `task_offers`, `task_events` (timeline of every decision with reasons), `calls`; `monitor_alerts` gains `task_id`.
The agent is **deterministic code with narrow, audited powers** (`services/dispatch.py`). An optional LLM may only *label* a
vendor reply with one of six intents (`services/intent.py`); the label is validated and cannot select actions, vendors or amounts.
- **Ranking**: active vendors, category match, no expired documents, under per-vendor capacity, health >= minimum, a usable
  channel; score = health (70 if unscored) - 10 x active tasks + 5 for >=90% responsiveness. Excluded vendors are listed with reasons.
- **Hard gates (no one can override, human or agent)**: expired compliance document; capacity; vendor must be active and in the org.
- **Auto-assign** needs ALL of: `auto_assign` on, task budget set and <= `max_auto_budget_cents`, vendor quote <= task budget,
  gates still pass at acceptance time. Otherwise `pending_approval` (needs `approval:decide`). The vendor never sees the budget.
- **One live offer at a time**; decline/expiry/no-answer moves to the next vendor for `agent_managed` tasks, up to `max_vendors_per_task`.
- **Replies are routed, never trusted**: match by `Ref` code or the single open offer/task; two open offers with no ref, mixed
  signals ("sure but I can't"), negated completion ("not done yet") => flagged for a human, nothing changes. A vendor can only
  *claim* completion (`pending_review`); a person completes it.
- **Voice**: adapter interface with `twilio` (live), `console` (dev), and `none` (production without credentials). Twilio calls
  use signed TwiML, speech gathering, status callbacks, and machine-detection callbacks. Enforced regardless of provider:
  policy switch, per-vendor opt-out ("stop calling" sets it), calling hours in the org timezone (Mon-Sat), daily cap,
  mandatory AI disclosure line in every script, and only vendor speech is read as the answer.
- **Task monitoring** (`services/task_monitor.py`, runs inside the monitoring pass): expire offers + re-dispatch, status check-ins on
  stale agent-managed tasks (capped), alerts `task_overdue`, `task_due_soon`, `task_stale`, `task_needs_human`. It never reassigns or cancels.
