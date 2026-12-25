# Development checklist
## Phase 1 — Foundation
- [x] Monorepo structure
- [x] Backend (FastAPI, SQLAlchemy 2, Pydantic v2)
- [x] Schema + Alembic migration (orgs, users, refresh_tokens, audit_logs) — verified upgrade + `alembic check` clean on SQLite
- [x] Auth: JWT + refresh rotation/reuse detection, lockout, rate limit
- [x] RBAC (9 roles, permission matrix) + tenant isolation + tests
- [x] Hash-chained immutable audit log + verify endpoint
- [x] Docker/Compose, .env.example, super-admin bootstrap script
- [x] React/Vite operations console: login, overview, properties, work orders and vendors
- [ ] Migration verified against Postgres — NOT run (no Postgres in my sandbox); only SQLite
- [ ] Docker build not executed in my sandbox
## Added after Phase 1: vendors, vendor communication, vendor monitoring
- [x] Vendor registry, documents, performance events, vendor portal login (migration 0002; `alembic check` clean on SQLite)
- [x] Two-way messaging: staff send, inbox, vendor portal, inbound webhook, opt-out, caps, audit (30 new tests, 53 total)
- [x] Monitoring: scorecards, 5 alert rules, dedupe/auto-resolve, reminders, scheduler + cron script
- [x] Twilio SMS adapter, signed inbound callbacks and delivery-status callbacks
- [x] Twilio voice adapter, signed TwiML, speech-result, call-status and machine-detection callbacks
- [ ] Real SMTP delivery — only the console adapter was exercised; SMTP code is untested against a server
- [ ] Inbound email/SMS relay to the webhook (provider-specific payload mapping not written)
- [ ] Migration 0002 on Postgres (SQLite only); in-memory rate limiter is per-process; scheduler runs in every worker (run one worker or use cron)
- [ ] Vendor document file upload (only metadata + expiry date today); document-upload via portal
- [x] AI dispatch agent: ranking, outreach, accept/decline handling, policy-limited auto-assign, approvals, task timeline (migration 0003)
- [x] Task monitoring: offer expiry + re-dispatch, check-ins, 4 task alert kinds
- [x] Real-estate property registry and property-linked preservation/maintenance work orders
- [ ] Live Twilio account verification — integration is implemented and tested with fakes; no live provider account was exercised
- [ ] LLM reply classifier (`ANTHROPIC_API_KEY`) is implemented behind a validated interface but only tested with a fake; never run against the live API
- [ ] Negotiation/counter-offers, multi-vendor parallel offers, re-assignment of overdue tasks (deliberately human-only for now)
- [ ] Calling-hours use the org timezone, not the vendor's; legal rules for AI calls and recording consent vary by country: get legal review before enabling `voice_enabled`

## Phases 2–8 (remaining, beyond the above): not started
