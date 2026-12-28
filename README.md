<div align="center">

# Vengreet

### AI-assisted vendor operations for property preservation and maintenance

Find the right vendor, dispatch the job, follow it up, and escalate to a person when judgment is needed.

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Demo](#screenshots-and-demo) · [Getting started](#7-getting-started) · [Architecture](#3-system-architecture) · [API](#10-api-reference) · [Limitations](#13-known-limitations--roadmap)

</div>

---

Vengreet keeps a registry of your vendors, communicates through a portal, email, Twilio SMS and Twilio voice, assigns work within limits you set, and monitors every job afterwards.

> **Core principle:** the AI acts only inside limits that people set, and every decision is explained and audited.

> **Project status:** FastAPI backend and React operations console. Twilio SMS and voice are integrated; live delivery requires provider credentials and a public HTTPS callback URL. See [Known limitations](#13-known-limitations--roadmap).

## Table of contents

- [Screenshots and demo](#screenshots-and-demo)

1. [Overview](#1-overview)
2. [Feature summary](#2-feature-summary)
3. [System architecture](#3-system-architecture)
4. [How the AI dispatch agent works](#4-how-the-ai-dispatch-agent-works)
5. [Tech stack](#5-tech-stack)
6. [Project structure](#6-project-structure)
7. [Getting started](#7-getting-started)
8. [Configuration](#8-configuration)
9. [Roles and permissions](#9-roles-and-permissions)
10. [API reference](#10-api-reference)
11. [Data model](#11-data-model)
12. [Security and safety model](#12-security-and-safety-model)
13. [Known limitations & roadmap](#13-known-limitations--roadmap)
14. [Testing](#14-testing)
15. [Further documentation](#15-further-documentation)

---

## Screenshots and demo

<div align="center">

<img src="docs/demo/vengreet-demo.gif" alt="Demo: work orders dispatched to vendors by SMS and voice call" width="800">

<a href="docs/demo/vengreet-demo.mp4">Watch the video with sound (MP4)</a>

</div>

> Recorded against the real FastAPI backend and React console with sample data. Twilio is replaced by the local stand-in in [`local-test/`](local-test/README.md), so no real text or call is sent. The "vendor phone" screens are a demo view, not part of the console, and the call audio is synthesised.

### SMS dispatch

<table>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/07-sms-offer.png" alt="Agent texts the job offer"><br><sub><b>Agent texts the job offer</b></sub></td>
<td width="50%" align="center"><img src="docs/screenshots/08-sms-reply.png" alt="Vendor accepts by SMS"><br><sub><b>Vendor accepts by SMS</b></sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/06-new-work-order.png" alt="Create the work order"><br><sub><b>Create the work order</b></sub></td>
<td width="50%" align="center"><img src="docs/screenshots/09-sms-pending-approval.png" alt="Over budget: approve in the console"><br><sub><b>Over budget: approve in the console</b></sub></td>
</tr>
</table>

### Voice call dispatch

<table>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/10-voice-call.png" alt="Agent calls with an AI disclosure"><br><sub><b>Agent calls with an AI disclosure</b></sub></td>
<td width="50%" align="center"><img src="docs/screenshots/11-voice-answer.png" alt="Vendor accepts by voice"><br><sub><b>Vendor accepts by voice</b></sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/12-voice-result.png" alt="Result in the console"><br><sub><b>Result in the console</b></sub></td>
<td width="50%" align="center"><img src="docs/screenshots/02-overview.png" alt="Operations overview"><br><sub><b>Operations overview</b></sub></td>
</tr>
</table>

### Operations console

<table>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/01-login.png" alt="Sign in"><br><sub><b>Sign in</b></sub></td>
<td width="50%" align="center"><img src="docs/screenshots/03-add-property.png" alt="Add a property"><br><sub><b>Add a property</b></sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/04-properties.png" alt="Property registry"><br><sub><b>Property registry</b></sub></td>
<td width="50%" align="center"><img src="docs/screenshots/05-vendors.png" alt="Vendor registry"><br><sub><b>Vendor registry</b></sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/13-settings.png" alt="Automation settings"><br><sub><b>Automation settings</b></sub></td>
<td width="50%" align="center"><img src="docs/screenshots/14-invoices.png" alt="Invoices and payments"><br><sub><b>Invoices and payments</b></sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/screenshots/15-messages-calls.png" alt="Messages and call transcripts"><br><sub><b>Messages and call transcripts</b></sub></td>
</tr>
</table>

To record again, start from an empty database, follow [`local-test/README.md`](local-test/README.md) to start both servers and the console, then run `python local-test/record_demo.py` (also needs Playwright, ffmpeg and espeak-ng) instead of `scenario.py`.

---

## 1. Overview

Companies that rely on many outside vendors (plumbers, electricians, couriers, contractors) spend much of their time on the same loop: *find a vendor, ask if they can do it, wait, chase, confirm, check progress, chase again, record how it went.* Vengreet automates that loop and keeps humans in control of the decisions that matter.

| You want to... | Vengreet does |
|---|---|
| Keep track of vendors, their contact details and compliance documents | Vendor registry with documents, expiry dates and performance history |
| Talk to vendors | Two-way messaging over portal, email and SMS, an inbox for replies, and AI voice calls |
| Hand a job to the right vendor | An agent ranks eligible vendors, contacts them one at a time, handles accept/decline/no-answer and assigns within your rules |
| Know how vendors are doing | Explainable health scores built from reply speed, on-time delivery, quality and document validity |
| Know how a task is going | Offer expiry, automatic status check-ins, and alerts for overdue, due-soon, silent and flagged tasks |
| Stay in control and prove what happened | Role-based access, per-company data isolation and a tamper-evident audit log |

**Multi-tenant:** each company (organization) only ever sees its own data. A platform *super admin* creates organizations.

---

## 2. Feature summary

### Added in this version
- Console screens for work-order actions, messages and call transcripts, vendors, alerts, users, settings, organizations and the vendor portal
- Compliance document upload (PDF, PNG or JPEG, up to 5 MB), stored in the database
- Invoices: record, approve, reject and mark paid. **No money is moved**; there is no payment gateway
- Set `REDIS_URL` to share rate limits and run monitoring once across several API processes
- `python scripts/twilio_check.py +YOURNUMBER` sends one real SMS and call to check a live Twilio account

### Foundation
- JWT authentication with refresh-token rotation and reuse detection, account lockout, login rate limiting
- 9 roles with a deterministic permission matrix
- Strict tenant isolation (cross-tenant lookups return `404`, never `403`)
- Hash-chained, append-only audit log with a verification endpoint

### Real-estate work operations
- Property registry with address, occupancy, property type, access notes and inspection date
- Property-linked preservation and maintenance work orders
- AI dispatch, vendor eligibility, one-at-a-time offers, policy-limited assignment and human approval
- Operations dashboard for active jobs, attention queue, property coverage and vendor capacity

### Vendors and communication
- Vendor registry: contact details, category, status, preferred channel, opt-outs
- Compliance documents with expiry dates; performance events (on-time, late, quality pass/fail, complaint)
- **Vendor portal**: a vendor login that can only see its own messages, offers and tasks
- Messaging over **portal / email (SMTP) / SMS**, with reply tracking, "requires reply" deadlines and read status
- Inbound replies through an authenticated webhook; `STOP` and "stop calling" opt-outs are honoured automatically
- Per-vendor daily send cap, subject-line header-injection protection, delivery failures recorded (never hidden)

### AI dispatch agent
- Ranks eligible vendors with plain-language reasons; dry-run endpoint shows who would be contacted
- Contacts the best vendor by message or **voice call** (urgent tasks), one offer at a time
- Handles accept / decline / no answer / expiry and moves on to the next vendor
- **Policy-limited auto-assignment**; everything else waits for human approval
- Reads free-text vendor replies into a fixed set of intents (rules first, optional LLM label)
- Every decision is written to a task timeline and the audit log

### Monitoring
- **Vendor health score** (0-100) with reasons; status `healthy` / `watch` / `at_risk` / `insufficient_data`
- **Vendor alerts:** expired / expiring documents, unanswered messages, low health, inactivity
- **Task monitoring:** expiring offers, automatic status check-ins, alerts for overdue / due-soon / silent / needs-a-human tasks
- Alerts de-duplicate and auto-resolve when the problem clears; humans can acknowledge, resolve, or send a fixed-wording reminder
- Runs on an in-process schedule, from cron, or on demand

---

## 3. System architecture

Vengreet is a **modular monolith**: one FastAPI service, one relational database. Layers only call downward.

```mermaid
flowchart LR
  subgraph Clients
    S["Staff and admins<br/>(React operations console)"]
    VP["Vendor portal user"]
    EXT["Email / SMS / voice provider"]
  end

  subgraph API["FastAPI  /api/v1"]
    AUTH["auth, users, orgs"]
    PROP["properties"]
    VEN["vendors, documents, events"]
    MSG["messages, portal"]
    TSK["tasks, automation policy, calls"]
    MON["monitoring"]
    WH["webhooks<br/>inbound-message, call-result"]
  end

  subgraph Services["Services (business rules)"]
    DSP["dispatch agent"]
    INT["intent<br/>reply labelling"]
    MS["messaging"]
    VO["voice"]
    MN["monitoring + task_monitor"]
    AU["audit<br/>hash chain"]
  end

  DB[("Relational DB<br/>Postgres / SQLite dev")]
  SCH[["Scheduler<br/>in-process loop or cron"]]

  S --> API
  VP --> API
  EXT -- "shared-secret webhook" --> WH
  API --> Services
  WH --> MS
  DSP --> INT
  DSP --> MS
  DSP --> VO
  MN --> DSP
  Services --> AU
  Services --> DB
  SCH --> MN
  MS -- "SMTP / portal / (SMS adapter)" --> EXT
  VO -- "voice adapter (stub)" --> EXT
```

### Layers

| Layer | Location | Responsibility |
|---|---|---|
| API | `backend/app/api/v1/` | HTTP, validation, permission checks, tenant scoping. No business rules. |
| Schemas | `backend/app/schemas/` | Pydantic request/response models |
| Services | `backend/app/services/` | All business rules: dispatch, messaging, voice, monitoring, audit |
| Models | `backend/app/models/` | SQLAlchemy 2 tables |
| Core | `backend/app/core/` | Config, DB session, security, permissions, rate limiting |

### Design principles
1. **The agent is deterministic code with narrow powers.** Ranking, eligibility, budget limits and assignment are plain rules. An LLM, if enabled, may only *label* a reply with one of six intents.
2. **Untrusted input is data, never instructions.** Vendor replies, emails and call transcripts are stored and classified; they can never name an action, a vendor or an amount to approve.
3. **Humans own consequential decisions.** The agent never suspends, reassigns, cancels, marks work complete or overrides a compliance gate.
4. **Everything is explainable.** Scores carry reasons; agent actions carry rationale; the audit log records who (user / agent / system) did what.
5. **Safe by default.** Auto-assignment and voice calling are both **off** until an admin enables them.

---

## 4. How the AI dispatch agent works

```mermaid
flowchart TD
  A[Create task<br/>agent_managed = true] --> B[Rank eligible vendors]
  B -->|none eligible| H1[Flag for a person]
  B --> C[Contact top vendor<br/>portal / email / SMS / voice]
  C --> D{Vendor answer}
  D -->|declines / no answer / offer expires| E{More vendors<br/>within limit?}
  E -->|yes| B
  E -->|no| H1
  D -->|accepts| F{Inside policy limits?<br/>auto-assign ON, budget set and ≤ cap,<br/>quote ≤ budget, compliance OK, capacity OK}
  F -->|yes| G[Assigned by agent]
  F -->|no| H2[Pending approval<br/>person approves]
  H2 --> G
  G --> I[Monitor: progress updates,<br/>status check-ins, alerts]
  I -->|vendor says done| J[Pending review]
  J -->|person completes| K[Completed<br/>on-time / late recorded in vendor score]
  I -->|silent / delayed / overdue| H3[Alert + flag for a person]
```

### Who is eligible, and how they are ranked
A vendor must be **active**, match the task **category**, have **no expired compliance document**, be **under its capacity**, meet the **minimum health score**, and be reachable on some channel. Score = health score (70 if unscored) − 10 × active tasks + 5 for ≥ 90% reply rate. `GET /tasks/{id}/candidates` returns the ranked list *and* every excluded vendor with the reason.

### Auto-assignment rules (all must hold)
1. The organization turned `auto_assign` on.
2. The task has a budget, at or below `max_auto_budget_cents`.
3. The vendor's quote is at or below the task budget (vendors never see the budget).
4. The vendor still has no expired document and has capacity at the moment of acceptance.

Otherwise the task becomes `pending_approval` with the reason, and a person with `approval:decide` approves.

### How vendor replies are understood
Replies are matched to the right offer or task using the **reference code** in the message (or the single open item). They are classified as `accept`, `decline`, `done`, `progress`, `blocked` or `unclear`:
- Conflicting wording ("sure, but I can't before Friday") → `unclear`
- Negated completion ("not done yet", "almost finished") → never marks work done
- Two open offers and no reference code → flagged, nothing changes
- Anything `unclear` flags the task for a person and changes no state

### Voice calls
Calls are used for urgent tasks (or vendors who prefer voice) **only if** voice is enabled, the vendor has not opted out, it is within calling hours in the organization's timezone, and the daily cap allows. Every script starts with an AI disclosure. Twilio provides the call TwiML, gathers speech, and posts signed outcomes to `/webhooks/twilio/voice-result`, `/call-status`, and `/machine-detection`; only the vendor's speech is read as the answer. If a call isn't allowed, the agent falls back to a message.

### Monitoring a specific task
`GET /tasks/{id}` returns the task, its offers, a **monitor block** (`on_track` / `at_risk` / `overdue`, hours to due, hours since last update, check-ins sent), and the full **timeline**. Each monitoring pass also: expires stale offers and re-dispatches, sends capped status check-ins on silent agent-managed tasks, and raises `task_overdue`, `task_due_soon`, `task_stale` and `task_needs_human` alerts.

---

## 5. Tech stack

| Area | Choice |
|---|---|
| Language / framework | Python 3.12+, FastAPI, Pydantic v2 |
| Database | PostgreSQL 16 (production); SQLite for local tests |
| ORM / migrations | SQLAlchemy 2.0, Alembic (batch mode, SQLite-safe) |
| Auth | PyJWT (HS256), bcrypt |
| Email | stdlib `smtplib` (SMTP) |
| Optional LLM | Anthropic API, used only to label replies |
| SMS / voice provider | Twilio REST + signed webhooks |
| Frontend | React 19, TypeScript, Vite |
| Containers | Docker, Docker Compose (Postgres + Redis + API + Nginx frontend) |
| Tests | pytest, httpx / FastAPI TestClient |

Redis is provisioned in `docker-compose.yml` for future use (shared rate limits, background workers). The current code does not require it.

---

## 6. Project structure

<details>
<summary><b>Show directory tree</b></summary>

```
vengreet/
├── README.md
├── docker-compose.yml
├── .env.example
├── docs/
│   ├── ARCHITECTURE.md          # design notes, tenancy, audit, agent rules
│   └── CHECKLIST.md             # what is done / not done
├── scripts/
│   ├── create_superadmin.py     # bootstrap the first platform admin
│   └── run_monitor.py           # one monitoring pass (for cron)
├── frontend/
│   ├── src/                     # React operations console
│   └── Dockerfile / nginx.conf
└── backend/
    ├── Dockerfile
    ├── alembic.ini
    ├── requirements.txt / requirements-dev.txt
    ├── migrations/versions/     # 0001 foundation through 0004 property work orders
    ├── tests/                   # 114 tests
    └── app/
        ├── main.py              # app factory, routers, monitoring scheduler
        ├── api/
        │   ├── deps.py          # auth, permission and tenant helpers
        │   └── v1/              # auth, users, organizations, properties, vendors,
        │                        # messages, portal, webhooks, monitoring, tasks
        ├── core/                # config, db, security, permissions, ratelimit
        ├── models/              # organization, property, vendor, task, communication, audit, alert
        ├── schemas/             # common, properties, vendors, tasks
        └── services/
            ├── audit.py         # hash-chained audit log
            ├── messaging.py     # channel adapters, opt-out, caps, inbound handling
            ├── voice.py         # voice adapter + calling rules
            ├── intent.py        # reply -> intent (rules + optional LLM label)
            ├── dispatch.py      # the agent: rank, contact, accept/decline, assign, check in
            ├── monitoring.py    # vendor scorecards + alert engine
            └── task_monitor.py  # task-level monitoring actions and alerts
```

`agents/`, `ml/`, `repositories/`, `integrations/`, `tasks/` and `utils/` under `app/` are empty placeholders reserved for later phases.

</details>

---

## 7. Getting started

### Run the tests (no database needed)
```bash
cd backend
pip install -r requirements-dev.txt
pytest -q          # 120 passed
```

### Run the operations console
```bash
cd frontend
npm install
npm run dev
```

The Vite server runs on `http://localhost:5173` and proxies `/api` to the backend at `http://localhost:8000`.

### Run with Docker
```bash
cp .env.example .env
# set a strong secret:  python -c "import secrets;print(secrets.token_urlsafe(48))"  -> JWT_SECRET
docker compose up --build        # migrations run automatically on start
```
API docs (Swagger UI): <http://localhost:8000/api/docs>. The React console is available at <http://localhost:3000> from Docker Compose.

### Configure Twilio SMS and voice

Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_SMS_FROM`, `TWILIO_VOICE_FROM`, and a public HTTPS `TWILIO_WEBHOOK_BASE_URL`.
Vengreet creates signed Twilio callbacks automatically. Configure the Twilio SMS number's inbound webhook as:

```text
https://your-public-host/api/v1/webhooks/twilio/inbound?org_slug=acme
```

Use `org_slug` for explicit tenant routing. If omitted, Vengreet accepts the reply only when the sender phone matches exactly one vendor across the database. Twilio status callbacks and voice TwiML callbacks are generated by the application and use the same public base URL.

### Create the first super admin
```bash
SUPERADMIN_PASSWORD='a-long-password' \
python scripts/create_superadmin.py you@company.com "Your Name"
```
(`DATABASE_URL` must point at the same database the API uses.)

### First-run walkthrough
```text
1. POST /api/v1/auth/login                      as the super admin
2. POST /api/v1/organizations                   creates a company and its first company admin
3. Log in as the company admin, then:
   PUT  /api/v1/automation/policy               set limits (auto_assign, max_auto_budget_cents, ...)
   POST /api/v1/properties                     add a property
   POST /api/v1/vendors                         add vendors (category must match task categories)
   POST /api/v1/vendors/{id}/portal-user        give a vendor a portal login (optional)
4. POST /api/v1/tasks  {"title": "...", "property_id": "...", "work_order_type": "maintenance",
                        "category": "plumbing", "budget_cents": 50000,
                        "agent_managed": true}   the agent starts contacting vendors immediately
5. GET  /api/v1/tasks/{id}                       watch the timeline and monitor block
6. GET  /api/v1/monitoring/alerts                see what needs a person
```

### Monitoring schedule
Choose one:
- In-process: set `MONITOR_INTERVAL_MINUTES=15` (runs inside the API process; with several workers each runs it, so prefer cron there)
- Cron / scheduled container: `python scripts/run_monitor.py`
- On demand: `POST /api/v1/monitoring/run`

---

## 8. Configuration

<details>
<summary><b>Show environment variables and dispatch policy</b></summary>

All settings are environment variables (see `.env.example`).

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` enforces a strong `JWT_SECRET` and disables the dev console adapters |
| `DATABASE_URL` | SQLite file | Use `postgresql+psycopg://...` in production |
| `JWT_SECRET` | dev value | **Must** be ≥ 32 random chars in production |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | 15 / 14 | Token lifetimes |
| `MAX_FAILED_LOGINS` / `LOCKOUT_MINUTES` | 5 / 15 | Account lockout |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed origins |
| `INBOUND_WEBHOOK_SECRET` | empty | Shared secret for both webhooks. **Empty disables them.** |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | empty | Email delivery. Empty in development uses a console adapter that sends nothing |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | empty | Twilio API credentials; required for live SMS and voice |
| `TWILIO_SMS_FROM`, `TWILIO_VOICE_FROM` | empty | Twilio sender numbers |
| `TWILIO_WEBHOOK_BASE_URL` | empty | Public HTTPS origin used for signed Twilio callback URLs |
| `MAX_OUTBOUND_PER_VENDOR_PER_DAY` | 20 | Per-vendor message cap |
| `MAX_CALLS_PER_VENDOR_PER_DAY` | 3 | Per-vendor call cap |
| `DEFAULT_REPLY_HOURS` | 24 | Default reply deadline for "requires reply" messages |
| `MONITOR_INTERVAL_MINUTES` | 0 | In-process monitoring interval; 0 = off |
| `DOC_EXPIRY_WARNING_DAYS` / `INACTIVE_VENDOR_DAYS` | 30 / 60 | Alert thresholds |
| `ANTHROPIC_API_KEY`, `LLM_MODEL` | empty | Optional reply-labelling LLM |

### Per-organization dispatch policy (`PUT /api/v1/automation/policy`)
Stored per company; every automation is **off** until an admin enables it.

| Key | Default | Meaning |
|---|---|---|
| `auto_assign` | `false` | Master switch for assigning without a human |
| `max_auto_budget_cents` | `0` | Auto-assign only tasks with a budget at or under this |
| `min_health_score` | `60` | Vendors below this are not contacted |
| `allow_unscored_vendors` | `true` | Allow vendors with no history |
| `max_active_tasks_per_vendor` | `3` | Capacity limit |
| `max_vendors_per_task` | `3` | How many vendors the agent may approach for one task |
| `offer_hours` | `4` | How long an offer stays open |
| `stale_hours` / `checkin_reply_hours` / `max_checkins` | `24` / `6` / `3` | Check-in behaviour |
| `due_soon_hours` | `24` | "Due soon" alert window |
| `voice_enabled` / `voice_for_urgent` | `false` / `true` | Voice calling switches |
| `calling_hours_start` / `calling_hours_end` / `timezone` | `9` / `18` / `UTC` | Calling window (Mon-Sat) |

</details>

---

## 9. Roles and permissions

<details>
<summary><b>Show permission matrix</b></summary>

Permissions are decided by a fixed matrix in `app/core/permissions.py`; they are never decided by an AI.

| Capability | Super admin | Company admin | Vendor mgr | Ops mgr | Finance mgr | Compliance | QC inspector | Auditor | Vendor (portal) |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Manage organizations | ✓ | | | | | | | | |
| Manage users | ✓ | ✓ | | | | | | | |
| Read audit log | ✓ | ✓ | | | | ✓ | | ✓ | |
| Read vendors | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| Create / edit vendors, documents | ✓ | ✓ | ✓ | | | | | | |
| Suspend / terminate vendors | ✓ | ✓ | ✓ | | | ✓ | | | |
| Send messages to vendors | ✓ | ✓ | ✓ | ✓ | | | | | |
| Read messages and calls | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | | ✓ | |
| Create / edit tasks | ✓ | ✓ | ✓ | ✓ | | | | | |
| Dispatch, assign, complete tasks | ✓ | ✓ | ✓ | ✓ | | | | | |
| Approve pending assignments | ✓ | ✓ | | ✓ | ✓ | | | | |
| Edit automation policy | ✓ | ✓ | | | | | | | |
| Run / manage monitoring alerts | ✓ | ✓ | ✓ | ✓ | | ✓ | | | |
| Read tasks, scorecards, alerts | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| Use the vendor portal | | | | | | | | | ✓ |

The **vendor** role can do nothing except use `/portal/*`, and every portal query is pinned to the one vendor linked to that login.

</details>

---

## 10. API reference

<details>
<summary><b>Show all endpoints</b></summary>

Base path `/api/v1`. Interactive docs at `/api/docs`. Lists are paginated (`limit`, `offset`) and return `{items, total, limit, offset}`. Send `Authorization: Bearer <access_token>`.

### Authentication, users, organizations, audit
| Method & path | Purpose |
|---|---|
| `POST /auth/login`, `/auth/refresh`, `/auth/logout`; `GET /auth/me` | Sessions |
| `POST /organizations`; `GET /organizations`, `/organizations/{id}` | Super admin creates a company + first admin |
| `POST/GET /users`; `PATCH/DELETE /users/{id}` | User management |
| `GET /audit-logs`; `GET /audit-logs/verify` | Read the audit log; verify the hash chain |

### Vendors
| Method & path | Purpose |
|---|---|
| `POST/GET /vendors`; `GET/PATCH/DELETE /vendors/{id}` | Vendor registry (search with `q`, filter by `status`) |
| `POST /vendors/{id}/portal-user` | Create the vendor's portal login |
| `POST/GET /vendors/{id}/documents`; `DELETE .../{doc_id}` | Compliance documents with expiry |
| `POST/GET /vendors/{id}/events` | Record / list performance events |
| `GET /vendors/{id}/scorecard` | Explainable health score |

### Properties
| Method & path | Purpose |
|---|---|
| `POST/GET /properties` | Create properties and list/search by address, city or postal code |
| `GET/PATCH /properties/{id}` | Read or update property, occupancy, access and inspection details |

### Talking to vendors
| Method & path | Purpose |
|---|---|
| `POST /vendors/{id}/messages` | Send (channel `email`/`sms`/`portal`, optional `requires_reply`) |
| `GET /vendors/{id}/messages` | A vendor's full thread |
| `GET /messages` (`unread`, `direction`, `vendor_id`); `POST /messages/{id}/read` | Staff inbox |
| `GET /calls` | AI voice-call log |
| `POST /webhooks/inbound-message` | Provider delivers an email/SMS reply (header `X-Webhook-Secret`) |
| `POST /webhooks/call-result` | Voice provider reports how a call ended (same secret) |
| `POST /webhooks/twilio/inbound` | Signed Twilio SMS reply; add `?org_slug=<slug>` for explicit tenant routing |
| `POST /webhooks/twilio/message-status` | Signed Twilio SMS delivery status |
| `POST /webhooks/twilio/voice` | Signed Twilio call TwiML with speech gathering |
| `POST /webhooks/twilio/voice-result` | Signed Twilio speech result; feeds the agent safely |
| `POST /webhooks/twilio/call-status` · `/machine-detection` | Signed call outcome / voicemail callbacks |

### Tasks and the agent
| Method & path | Purpose |
|---|---|
| `POST/GET /tasks`; `GET/PATCH /tasks/{id}` | Create property-linked preservation/maintenance work orders, list, inspect (task + offers + monitor + timeline) |
| `GET /tasks/{id}/candidates` | Dry run: ranked vendors and exclusions with reasons |
| `POST /tasks/{id}/dispatch` | Ask the agent to contact the next vendor |
| `POST /tasks/{id}/assign` | Assign a vendor manually (compliance gate still applies) |
| `POST /tasks/{id}/approve` | Approve a vendor's accepted offer |
| `POST /tasks/{id}/checkin` | Send a status check now |
| `POST /tasks/{id}/complete` · `/cancel` · `/clear-attention` | Close, cancel, or mark a flag reviewed |
| `GET/PUT /automation/policy` | Read / change the organization's limits |

### Monitoring
| Method & path | Purpose |
|---|---|
| `POST /monitoring/run` | Run a pass now |
| `GET /monitoring/overview` | Counts by health, open alerts by severity, lowest-scoring vendors |
| `GET /monitoring/alerts` | Filter by `status`, `severity`, `vendor_id` |
| `POST /monitoring/alerts/{id}/acknowledge` · `/resolve` | Triage |
| `POST /monitoring/alerts/{id}/remind-vendor` | Send a fixed-template reminder tied to the alert |

### Vendor portal (vendor logins only)
| Method & path | Purpose |
|---|---|
| `GET /portal/me` | The vendor's own profile |
| `GET/POST /portal/messages`; `POST /portal/messages/{id}/read` | Conversation with the company |
| `GET /portal/offers`; `POST /portal/offers/{id}/respond` | See and accept / decline job offers (with an optional quote) |
| `GET /portal/tasks`; `POST /portal/tasks/{id}/progress` | See assigned tasks and report progress / completion / delay |

### Alert kinds
`doc_expired`, `doc_expiring`, `no_response`, `low_health`, `inactive`, `task_overdue`, `task_due_soon`, `task_stale`, `task_needs_human`

</details>

---

## 11. Data model

<details>
<summary><b>Show entity diagram and task statuses</b></summary>

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USERS : has
  ORGANIZATIONS ||--o{ VENDORS : owns
  ORGANIZATIONS ||--o{ PROPERTIES : owns
  ORGANIZATIONS ||--o{ TASKS : owns
  ORGANIZATIONS ||--o{ AUDIT_LOGS : "hash chain per org"
  USERS ||--o{ REFRESH_TOKENS : owns
  USERS |o--o| VENDORS : "portal login"
  VENDORS ||--o{ VENDOR_DOCUMENTS : has
  VENDORS ||--o{ VENDOR_EVENTS : "performance"
  VENDORS ||--o{ MESSAGES : thread
  VENDORS ||--o{ CALLS : receives
  VENDORS ||--o{ TASK_OFFERS : "is offered"
  VENDORS ||--o{ MONITOR_ALERTS : about
  PROPERTIES ||--o{ TASKS : "has work orders"
  TASKS ||--o{ TASK_OFFERS : has
  TASKS ||--o{ TASK_EVENTS : timeline
  TASKS ||--o{ CALLS : about
  TASKS ||--o{ MONITOR_ALERTS : about
  TASKS }o--o| VENDORS : "assigned to"
```

Every business table carries `org_id`. Migrations: `0001` foundation, `0002` vendors / messaging / alerts, `0003` tasks / offers / calls / task alerts, `0004` properties / property-linked work orders, `0005` Twilio provider IDs / status.

**Task statuses:** `open` → `offered` → (`pending_approval`) → `assigned` → `in_progress` → `pending_review` → `completed` (or `cancelled`). A task with `attention_reason` set needs a person.

</details>

---

## 12. Security and safety model

- **Authentication:** bcrypt passwords (12+ chars), 15-minute access tokens, rotating refresh tokens with reuse detection (reuse revokes the whole token family), lockout after repeated failures, rate-limited login that does equal work for unknown users.
- **Tenant isolation:** non-super-admins are always pinned to their own organization, regardless of query parameters. Cross-tenant objects return `404`. Tests cover every task, vendor and alert endpoint.
- **Audit log:** append-only (the ORM blocks update/delete), SHA-256 hash-chained per organization; `GET /audit-logs/verify` detects tampering. Message bodies are deliberately **not** copied into it.
- **Webhooks:** disabled unless `INBOUND_WEBHOOK_SECRET` is set; constant-time secret comparison; duplicate deliveries are ignored; senders must match exactly one vendor in the named organization.
- **Prompt-injection resistance:** inbound text can only be labelled with a fixed intent. Tests include replies that try to approve assignments, raise budgets or mark documents verified.
- **Vendor-facing limits:** vendors never see task budgets; they can only claim completion; a vendor cannot see or answer another vendor's offers.
- **Contact consent:** per-channel opt-outs are honoured automatically; voice calls open with an AI disclosure and respect calling hours.
- **Production guard:** with `ENVIRONMENT=production` the app refuses a weak `JWT_SECRET`, and an unconfigured email/SMS/voice channel records the message as **failed** rather than pretending it was delivered.

---

## 13. Known limitations & roadmap

**Not done / not verified**
- **Twilio is live only when configured.** Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, sender numbers and a public HTTPS `TWILIO_WEBHOOK_BASE_URL`. The dev console adapter remains available without credentials.
- **Twilio voice is TTS + speech recognition, not a general-purpose conversational AI.** The agent still uses deterministic reply classification and human gates.
- **Inbound relay:** the generic JSON webhook is still intended for other email/SMS providers; Twilio has native signed form callbacks.
- **Provider credentials and callback URLs require deployment configuration.** Twilio has not been exercised against a live account in this environment.
- **LLM reply reader** is implemented but only tested with a fake classifier; it has never been run against the live API. The agent works without it.
- **PostgreSQL and Docker have not been exercised in this environment.** Backend tests and migration upgrade/checks ran on SQLite.
- Without `REDIS_URL`, rate limits and the scheduler are per-process. Redis support is tested with an in-memory fake, not a real server.
- Uploaded documents are not scanned for malware.

**Roadmap ideas:** price negotiation within limits, parallel offers, human-approved reassignment of overdue tasks, payment gateway, QC inspections, compliance policy Q&A, Postgres row-level security and deeper frontend workflows.

---

## 14. Testing

```bash
cd backend
pytest -q

cd ../frontend
npm install
npm run build
```
120 backend tests run without external services using in-memory SQLite. Coverage highlights: authentication and token rotation, role permissions, tenant isolation on every vendor/task/alert endpoint, property-linked work orders, audit-chain integrity, messaging guardrails (opt-out, caps, header injection, production failure recording), Twilio SMS/voice adapters and callbacks, webhook security and de-duplication, vendor scorecards and alert lifecycle, reply understanding (including negations and mixed signals), every auto-assign limit, the compliance hard gate, offer expiry and re-dispatch, check-ins, voice rules, and prompt-injection attempts. The React console is type-checked and production-built with Vite.

---

## 15. Further documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): tenancy, audit log, auth, agent permission matrix, messaging, monitoring and dispatch design in detail
- [`docs/CHECKLIST.md`](docs/CHECKLIST.md): what is built, what is verified, what is outstanding
- `/api/docs`: live, interactive API documentation once the server is running
