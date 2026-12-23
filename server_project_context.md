# Cortex Nova Hospital Portal — Project Context

> **AI Agent Guide:** This file is the single source of truth for the **Cortex Nova Hospital Portal** server repository (`d:\cortex-nova-hospital-portal`). Every file path, route, schema, database column, header, status code, diagram, and behavioral rule below is derived directly from the repository source code. Use it to generate technical documentation, API guides, onboarding manuals, and visual diagrams (architecture, sequence, ER, state machine, deployment).
>
> **Important Distinctions for Visuals & Docs:**
> 1. This repo is the **Hospital Server** (FastAPI backend + React/Vite admin portal). The Android paramedic app is a **separate repository** that communicates strictly over HTTP/HTTPS JSON REST APIs.
> 2. Three distinct credential mechanisms exist: **(a)** Staff/Admin JWT + HttpOnly refresh cookie + CSRF cookie, **(b)** Passwordless Paramedic opaque Bearer token (one-time claim after admin approval), and **(c)** Legacy pre-seeded `Device` token (`X-Device-Token` or `Authorization: Bearer`).
> 3. The frontend sidebar exposes **2 primary links** (`Clinical Record`, `Manage Users`), while legacy routes `/staff` and `/audit-logs` and endpoint `POST /api/v1/auth/register` remain active in code (see Section 14).

---

## 1. System Overview

**Cortex Nova Hospital Portal** is a full-stack clinical handover receiving server and web dashboard for hospitals. It:
- Accepts structured clinical handover notes (`ClinicalNote` / FHIR-like `Bundle` JSON) from field paramedic Android devices over REST APIs.
- Supports **passwordless paramedic onboarding** (`Name`, `email`, `Hospital`, optional `device_id`) with Hospital Admin approval (`Accept` / `Reject` / `Revoke`) and one-time secure bearer-token issuance.
- Cryptographically verifies incoming records using the **SHA-256 v2 hash-chain** algorithm (`payloadHash`, `auditHash`, `previousHash`) without mutating stored clinical JSON.
- Stores all entities in **Neon PostgreSQL** (via SQLAlchemy 2.x + `pg8000` with TLS; SQLite supported for local dev fallback and in-memory tests).
- Generates downloadable **ReportLab PDF handover reports** on demand and records access events in an immutable-style audit log (`record_access_logs`).
- Deploys as a **multi-service Vercel project** (`backend` + `frontend`) sharing a single public domain.

---

## 2. High-Level Architecture

```mermaid
flowchart LR
  subgraph External["External Clients"]
    ANDROID["Paramedic Android App\n(Separate Repo, Offline-First)"]
    BROWSER["Hospital Staff Browser\n(Admin / Doctor / Nurse)"]
  end

  subgraph Vercel["Vercel Multi-Service Project (Single Domain)"]
    ROUTER["Vercel Rewrites\n/api/(.*) -> backend\n/(.*) -> frontend"]
    FE["frontend Service\nReact 18 + Vite 6 SPA\n(output: dist)"]
    BE["backend Service\nFastAPI + SlowAPI\n(prefix: /api/v1)"]
  end

  subgraph Services["Backend Internal Modules"]
    AUTH["Auth & RBAC\nJWT + Refresh Cookie + CSRF"]
    PARAM["Paramedic Onboarding\nSignup / Claim / Review"]
    INGEST["Ingestion & Hash Verifier\nSHA-256 v2 + Deduplication"]
    PDF["PDF Generator\nReportLab BytesIO Stream"]
    AUDIT["Audit Trail\nrecord_access_logs"]
  end

  DB[("Neon PostgreSQL\n(pg8000 + TLS)\nSQLite in tests/fallback")]

  ANDROID -- "HTTPS JSON REST\n(Public signup/status;\nBearer token for /me & /records/ingest)" --> ROUTER
  BROWSER -- "HTTPS\n(Relative /api/v1,\nBearer JWT + Cookies)" --> ROUTER

  ROUTER -- "/(.*)" --> FE
  ROUTER -- "/api/(.*)" --> BE

  BE --> AUTH
  BE --> PARAM
  BE --> INGEST
  BE --> PDF
  BE --> AUDIT

  AUTH --> DB
  PARAM --> DB
  INGEST --> DB
  PDF --> DB
  AUDIT --> DB
```

---

## 3. Repository Layout

```text
cortex-nova-hospital-portal/
├── vercel.json                                    # Multi-service Vercel deployment config (backend + frontend)
├── requirements.txt                               # Root Python dependencies (legacy shim compatibility)
├── ANDROID_API_CONTRACT.md                        # External Android integration contract (passwordless flow)
├── project_context.md                             # This file
├── api/
│   └── index.py                                   # Legacy single-service shim importing backend/app/main.py
├── client-integration/                            # Reference snippet for Android offline queue (separate repo)
│   ├── README.md
│   └── serverQueue.ts                             # Store-and-forward queue using X-Device-Token
├── backend/
│   ├── .env.example                               # Environment variable template
│   ├── alembic.ini                                # Alembic configuration
│   ├── requirements.txt                           # Full backend + test dependencies
│   ├── alembic/
│   │   ├── env.py                                 # Online/offline Alembic runner (SSL for pg8000)
│   │   └── versions/
│   │       ├── b5bf28f28813_initial_schema.py     # Core tables (hospitals, users, devices, records, audit)
│   │       └── c1d2e3f4a5b6_add_paramedic_requests.py  # paramedic_requests + clinical_records.submitted_by_*
│   ├── app/
│   │   ├── main.py                                # FastAPI app factory, CORS, rate limiter, router mounting
│   │   ├── core/
│   │   │   ├── config.py                          # Pydantic Settings, DB URL normalization, CORS origin list
│   │   │   ├── security.py                        # Argon2 password hashing, SHA-256 token hash, JWT HS256
│   │   │   └── logging.py                         # JSON structured log formatter (PHI-safe fields)
│   │   ├── db/
│   │   │   ├── base.py                            # SQLAlchemy DeclarativeBase
│   │   │   ├── session.py                         # Engine builder (SQLite pragma / pg8000 SSL pool), get_db
│   │   │   └── seed.py                            # Idempotent dev seed (hospital, 3 staff users, 1 device)
│   │   ├── models/
│   │   │   ├── __init__.py                        # Re-exports all ORM models and enums
│   │   │   ├── hospital.py                        # Hospital
│   │   │   ├── user.py                            # User, StaffProfile, UserRole
│   │   │   ├── auth.py                            # RefreshToken
│   │   │   ├── clinical_record.py                 # Device, ClinicalRecord, RecordAssignment, VerificationStatus
│   │   │   ├── paramedic_request.py               # ParamedicRequest, ParamedicRequestStatus
│   │   │   └── audit.py                           # RecordAccessLog, IdempotencyKey, AuditAction
│   │   ├── schemas/
│   │   │   ├── auth.py                            # Login, Register, TokenResponse, Staff CRUD schemas
│   │   │   ├── paramedic.py                       # Signup, Status, Me, List, Reject schemas
│   │   │   └── clinical_note.py                   # ClinicalNoteIngest, IngestResponse, Summary, Detail, Stats
│   │   ├── services/
│   │   │   ├── hash_verifier.py                   # canonical_json, SHA-256 v2 block hash & chain verification
│   │   │   ├── ingestion.py                       # Validation, deduplication, hash check, DB persist + audit
│   │   │   └── pdf_generator.py                   # ReportLab PDF builder from stored clinical_data JSONB
│   │   └── api/
│   │       ├── deps.py                            # Auth dependencies: user, roles, CSRF, device, paramedic, ingest
│   │       └── v1/
│   │           ├── system.py                      # /health, /ready, /audit-logs
│   │           ├── auth.py                        # /auth/login, /register, /refresh, /logout, /me
│   │           ├── staff.py                       # /staff CRUD (CHIEF_DOCTOR only)
│   │           ├── paramedics.py                  # /paramedics signup/status/me + admin request management
│   │           └── records.py                     # /records/ingest, list, detail, /pdf
│   └── tests/
│       ├── conftest.py                            # In-memory SQLite + seeded TestClient fixtures
│       ├── test_system.py                         # /health, /ready
│       ├── test_auth_rbac.py                      # Login, refresh rotation, CSRF, RBAC, register
│       ├── test_ingestion.py                      # Verified chain, idempotency, conflict, tamper, list/detail
│       ├── test_pdf.py                            # Auth + PDF binary header check
│       └── test_paramedic_onboarding.py           # Full passwordless signup -> accept -> claim -> ingest -> revoke
└── frontend/
    ├── package.json                               # React 18, react-router-dom 7, lucide-react, Vite 6, TS 5.6
    ├── vite.config.ts                             # Dev server port 5173 with /api proxy -> http://127.0.0.1:8000
    ├── tsconfig.json
    └── src/
        ├── main.tsx                               # React root mount
        ├── App.tsx                                # Router & role-guarded protected routes
        ├── styles/app.css                         # Global stylesheet
        ├── types/clinical.ts                      # TypeScript API/DTO interfaces
        ├── api/client.ts                          # Fetch wrapper, in-memory JWT, refresh mutex, CSRF, PDF blob
        ├── context/
        │   ├── AuthContext.tsx                    # Session bootstrap via refresh cookie, login/register/logout
        │   └── ConnectivityContext.tsx            # Browser online + /health + /ready polling (12s) + modal
        ├── components/
        │   └── Layout.tsx                         # Sidebar (Clinical Record, Manage Users + badge), topbar status
        └── pages/
            ├── LoginPage.tsx                      # Hospital Server Admin Login (Admin / Pass / Submit)
            ├── DashboardPage.tsx                  # Clinical Record list, stats, search/filter/sort/pagination
            ├── RecordDetailPage.tsx               # Full clinical view, submitting paramedic info, Print/PDF
            ├── ManageUsersPage.tsx                # New Request (Accept/Reject) + Approved/Rejected/Revoked tabs
            ├── StaffManagementPage.tsx            # Legacy staff CRUD page (route /staff, no sidebar link)
            └── AuditLogsPage.tsx                  # Legacy audit table (route /audit-logs, no sidebar link)
```

---

## 4. Technology Stack

| Layer | Technology | Key Packages / Versions |
| --- | --- | --- |
| **Backend API** | Python + FastAPI | `fastapi>=0.115.6`, `uvicorn>=0.34.0`, `pydantic>=2.10.4`, `pydantic-settings>=2.7.0`, `python-multipart>=0.0.20` |
| **ORM & Migrations** | SQLAlchemy 2 + Alembic | `sqlalchemy>=2.0.36`, `alembic>=1.14.0` |
| **Database Driver** | Neon PostgreSQL (TLS) | `pg8000>=1.31.2` (active runtime driver), `psycopg>=3.2.3` (listed in `backend/requirements.txt`) |
| **Auth & Crypto** | JWT + Argon2 + SHA-256 | `PyJWT>=2.10.1` (`HS256`), `pwdlib[argon2]>=0.2.1`, stdlib `secrets`, `hashlib`, `hmac` |
| **Rate Limiting** | SlowAPI | `slowapi>=0.1.9` (per-client-IP via `get_remote_address`) |
| **PDF Generation** | ReportLab | `reportlab>=4.2.5` (in-memory `BytesIO`, letter page size) |
| **Frontend SPA** | React + TypeScript + Vite | `react@^18.3.1`, `react-router-dom@^7.1.1`, `lucide-react@^0.468.0`, `vite@^6.0.5`, `typescript@~5.6.2` |
| **Testing** | Pytest + HTTPX | `pytest>=8.3.4`, `pytest-asyncio>=0.25.0`, `httpx>=0.28.1` |
| **Hosting** | Vercel Multi-Service | `services.backend` (FastAPI) + `services.frontend` (Vite) |

---

## 5. Deployment, Networking & Environment Configuration

### 5.1 Vercel Multi-Service Configuration (`vercel.json`)
- **Services:**
  - `backend`: `root: "backend"`, `framework: "fastapi"`
  - `frontend`: `root: "frontend"`, `framework: "vite"`, `buildCommand: "npm run build"`, `outputDirectory: "dist"`
- **Public Rewrites (ordered most specific to least):**
  1. `/api/(.*)` → `{ "service": "backend" }`
  2. `/(.*)` → `{ "service": "frontend" }`
- **Bindings:** None required. `frontend` runs in the user's browser and calls relative `/api/v1/...` on the same origin; `backend` connects directly to Neon PostgreSQL via `DATABASE_URL`.
- **Legacy Note:** `api/index.py` exists as a shim importing `backend/app/main.py` for pre-services Vercel configs and is not targeted by the current `vercel.json`.

### 5.2 Local Development Communication
- **Frontend Vite Server:** `http://127.0.0.1:5173`
  - Proxies `/api` requests to `http://127.0.0.1:8000` (`changeOrigin: true`) in `frontend/vite.config.ts`, keeping browser calls same-origin in development.
- **Backend Uvicorn Server:** `http://127.0.0.1:8000` (API prefix `/api/v1`; OpenAPI docs at `/docs` and `/redoc` when `ENVIRONMENT != "production"`).
- **Android Client Base URLs:**
  - Android Emulator: `http://10.0.2.2:8000/api/v1` (requires backend bound to `0.0.0.0` or reachable host)
  - Physical device on LAN/USB: `http://<server-lan-ip>:8000/api/v1`
  - Production: `https://<your-project>.vercel.app/api/v1`

### 5.3 Environment Variables (`backend/app/core/config.py`)

| Variable | Type | Default | Purpose / Production Value |
| --- | --- | --- | --- |
| `APP_NAME` | `str` | `"Cortex Nova Hospital Portal"` | FastAPI title |
| `ENVIRONMENT` | `Literal` | `"development"` | `development \| staging \| production \| test`. In `production`: disables `/docs` & `/redoc`, forbids `*` in `CORS_ORIGINS`. |
| `LOG_LEVEL` | `str` | `"INFO"` | Root logger threshold |
| `DATABASE_URL` | `str` | `"sqlite:///./cortex_nova_dev.db"` | Neon PostgreSQL URL (see normalization rules below) |
| `JWT_SECRET_KEY` | `str` (min 32) | dev-only placeholder | HS256 signing key for staff/admin JWT access tokens (**must override in prod**) |
| `JWT_ALGORITHM` | `str` | `"HS256"` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `int` | `15` | Staff/Admin access JWT lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `int` | `7` | Staff/Admin refresh token DB & cookie lifetime |
| `COOKIE_SECURE` | `bool` | `false` | Set `true` in HTTPS production |
| `COOKIE_SAMESITE` | `Literal` | `"lax"` | `lax \| strict \| none` |
| `CORS_ORIGINS` | `str` | `"http://localhost:5173,http://127.0.0.1:5173"` | Comma-separated browser origins (no trailing slash). Production: `https://<project>.vercel.app` |
| `LOGIN_RATE_LIMIT` | `str` | `"10/minute"` | SlowAPI limit applied to `/auth/login`, `/auth/register`, `/auth/refresh`, `/paramedics/signup`, `/paramedics/status` |

> **Config Loading Location:** Pydantic Settings reads `.env` from the current working directory (`backend/.env` when running backend inside `backend/`). Note that root `.env` is ignored by git and not auto-read from `backend/` unless copied or injected via platform env vars.

### 5.4 Database URL Normalization & Pooling (`config.py` + `session.py`)
1. `normalize_postgres_url` strips optional leading `psql ` and surrounding quotes from pasted Neon commands.
2. Rewrites `postgres://`, `postgresql://`, and `postgresql+psycopg://` to **`postgresql+pg8000://`** (pure-Python driver compatible with Vercel serverless).
3. Strips `sslmode` and `channel_binding` query params (incompatible with `pg8000`) and enables TLS programmatically via `connect_args["ssl_context"] = ssl.create_default_context()`.
4. Pool settings for PostgreSQL: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=10`, `pool_recycle=300`.
5. Alembic (`backend/alembic/env.py`) uses `pool.NullPool` with the same `ssl_context` rule for `pg8000`.
6. SQLite mode enables `check_same_thread=False` and runs `PRAGMA foreign_keys=ON` on connect.

### 5.5 CORS Policy (`backend/app/main.py`)
- `allow_origins`: `settings.cors_origin_list` (no `*` allowed in `production`)
- `allow_credentials`: `True`
- `allow_methods`: `GET, POST, PATCH, DELETE, OPTIONS`
- `allow_headers`: `Content-Type, Authorization, X-CSRF-Token, X-Device-Token, Idempotency-Key`
- Native Android HTTP clients ignore CORS; CORS applies only to browser clients.

### 5.6 Seeded Development Data (`backend/app/db/seed.py`)
Idempotent helper (used by test fixtures and manual dev seeding):
- **Hospital:** `Cortex Nova General Hospital` (`CNH-MAIN`)
- **Staff Users:**
  - `chief@cortexnova.local` / `ChiefPassword123!` — `CHIEF_DOCTOR` (`EMP-CHIEF-001`, Emergency Medicine)
  - `doctor@cortexnova.local` / `DoctorPassword123!` — `DOCTOR` (`EMP-DOC-001`, Emergency Medicine)
  - `nurse@cortexnova.local` / `NursePassword123!` — `NURSE` (`EMP-RN-001`, Emergency Medicine)
- **Legacy Device:** `AMB-MEDIC-01` (`Medic 1`), token `cn-dev-medic1-token-change-in-prod` (stored SHA-256 hashed)

---

## 6. Database Schema & Entity-Relationship Model

### 6.1 Migration History
1. `b5bf28f28813_initial_schema.py` — Creates `hospitals`, `users`, `staff_profiles`, `refresh_tokens`, `devices`, `clinical_records`, `record_assignments`, `record_access_logs`, `idempotency_keys`.
2. `c1d2e3f4a5b6_add_paramedic_requests.py` — Creates `paramedic_requests` (with `paramedic_request_status` enum) and adds `submitted_by_id`, `submitted_by_name`, `submitted_by_email`, `submitted_by_hospital` to `clinical_records`.

### 6.2 ER Diagram

```mermaid
erDiagram
  hospitals ||--o{ staff_profiles : "employs"
  hospitals ||--o{ devices : "registers"
  hospitals ||--o{ clinical_records : "receives"
  hospitals ||--o{ paramedic_requests : "optional match"

  users ||--o| staff_profiles : "has profile"
  users ||--o{ refresh_tokens : "owns"
  users ||--o{ record_access_logs : "performs"
  users ||--o{ record_assignments : "assigned"
  users ||--o{ paramedic_requests : "reviewed_by"

  devices ||--o{ clinical_records : "source_device_id"
  devices ||--o{ idempotency_keys : "tracks"

  paramedic_requests ||--o{ clinical_records : "submitted_by_id"

  clinical_records ||--o{ record_assignments : "scoped to"
  clinical_records ||--o{ record_access_logs : "audited by"
  clinical_records ||--o{ idempotency_keys : "deduped by"

  hospitals {
    uuid id PK
    string hospital_name
    string hospital_code UK
    text address
    string contact_number
    timestamptz created_at
  }

  users {
    uuid id PK
    string full_name
    string email UK
    string password_hash
    enum role "CHIEF_DOCTOR | DOCTOR | NURSE"
    string employee_id UK
    bool is_active
    timestamptz last_login_at
    timestamptz created_at
    timestamptz updated_at
  }

  staff_profiles {
    uuid id PK
    uuid user_id FK "unique"
    uuid assigned_hospital_id FK
    string department
    string designation
    string phone_number
    string medical_license_number
    timestamptz created_at
  }

  refresh_tokens {
    uuid id PK
    uuid user_id FK
    string token_hash UK
    string jti UK
    timestamptz expires_at
    timestamptz revoked_at
    string replaced_by_jti
    string ip_address
    string user_agent
    timestamptz created_at
  }

  devices {
    uuid id PK
    string device_identifier UK
    string unit_call_sign
    uuid hospital_id FK
    string token_hash UK
    bool is_active
    timestamptz last_seen_at
    timestamptz created_at
  }

  paramedic_requests {
    uuid id PK "exposed as request_id"
    string name
    string email
    string hospital
    uuid hospital_id FK "nullable"
    string device_id
    enum status "PENDING | APPROVED | REJECTED | REVOKED"
    string claim_secret_hash "SHA-256 of 256-bit secret"
    string access_token_hash UK "nullable, SHA-256 only"
    timestamptz token_claimed_at "nullable"
    text rejection_reason "nullable"
    timestamptz reviewed_at "nullable"
    uuid reviewed_by FK "nullable -> users.id"
    timestamptz last_seen_at "nullable"
    timestamptz created_at
    timestamptz updated_at
  }

  clinical_records {
    uuid id PK
    string encounter_id "UK with hospital_id"
    string root_encounter_id
    string supersedes "nullable"
    string patient_reference "nullable"
    uuid source_device_id FK "nullable"
    uuid hospital_id FK
    timestamptz received_at
    timestamptz encounter_timestamp "nullable"
    jsonb clinical_data "raw payload minus pdfDocument"
    string payload_hash "SHA-256"
    string block_hash "SHA-256 v2"
    string previous_hash "SHA-256 or genesis"
    enum verification_status "VERIFIED | PARTIAL_CHAIN | UNVERIFIED | MISMATCH"
    string record_status "default PENDING"
    string schema_version "default v2"
    string department "default Emergency Medicine"
    uuid submitted_by_id FK "nullable -> paramedic_requests.id"
    string submitted_by_name "nullable"
    string submitted_by_email "nullable"
    string submitted_by_hospital "nullable"
    timestamptz created_at
  }

  record_assignments {
    uuid id PK
    uuid clinical_record_id FK
    uuid user_id FK
    uuid assigned_by FK "nullable"
    timestamptz assigned_at
  }

  record_access_logs {
    uuid id PK
    uuid user_id FK "nullable"
    uuid clinical_record_id FK "nullable"
    enum action "VIEW | DOWNLOAD_PDF | CREATE | UPDATE | INGEST | STAFF_UPDATE | LOGIN | LOGOUT"
    string ip_address "nullable"
    jsonb details "nullable"
    timestamptz timestamp
  }

  idempotency_keys {
    uuid id PK
    uuid device_id FK
    string idempotency_key "UK with device_id"
    string request_hash
    uuid clinical_record_id FK
    jsonb response_body
    timestamptz created_at
  }
```

### 6.3 Key Constraints & Enums
- **Enums:**
  - `user_role`: `CHIEF_DOCTOR`, `DOCTOR`, `NURSE`
  - `paramedic_request_status`: `PENDING`, `APPROVED`, `REJECTED`, `REVOKED`
  - `verification_status`: `VERIFIED`, `PARTIAL_CHAIN`, `UNVERIFIED`, `MISMATCH`
  - `audit_action`: `VIEW`, `DOWNLOAD_PDF`, `CREATE`, `UPDATE`, `INGEST`, `STAFF_UPDATE`, `LOGIN`, `LOGOUT`
- **Composite Unique Constraints:**
  - `clinical_records`: `uq_hospital_encounter(hospital_id, encounter_id)`
  - `record_assignments`: `uq_record_user_assignment(clinical_record_id, user_id)`
  - `idempotency_keys`: `uq_device_idempotency_key(device_id, idempotency_key)`
- **Note on JSON storage:** Models use `JSON().with_variant(JSONB, "postgresql")` so the same ORM works on both PostgreSQL (`JSONB`) and SQLite (`JSON`).
- **Patient Identifiers:** No dedicated `patients` table exists. Identifiers live in `clinical_records.patient_reference` (derived from `patient.patient_id`, else `patient.name`) and inside `clinical_records.clinical_data.patient`.

---

## 7. Authentication, Authorization & Security Flows

### 7.1 Staff / Admin Session Flow (JWT + Refresh Cookie + CSRF)
1. **Login (`POST /api/v1/auth/login`):**
   - Verifies email (lowercased/trimmed) + Argon2 password hash (`pwdlib`). Rejects inactive users with `403`.
   - Issues:
     - Short-lived HS256 **access JWT** (`sub`, `role`, `hospital_id`, `jti`, `type="access"`, `iat`, `exp`) returned in JSON body and held **in memory only** on the frontend (`frontend/src/api/client.ts`).
     - Opaque 48-byte **refresh token** stored SHA-256 hashed in `refresh_tokens`, sent in `HttpOnly` cookie `refresh_token` (`Path=/api/v1/auth`).
     - Opaque 24-byte **CSRF token** sent in non-HttpOnly cookie `csrf_token` (`Path=/`) and returned in JSON body (`csrf_token`).
2. **Refresh Rotation & Reuse Detection (`POST /api/v1/auth/refresh`):**
   - Requires `refresh_token` cookie **and** matching `X-CSRF-Token` header (constant-time `hmac.compare_digest`).
   - Rotates refresh token on every call (marks old token `revoked_at`).
   - **Reuse detection:** If an already-revoked refresh token is replayed, **all active refresh tokens for that user are revoked** immediately (`401`).
3. **CSRF Enforcement (`verify_csrf` in `deps.py`):**
   - Always enforced on `/auth/refresh` and `/auth/logout`.
   - Skipped for `GET/HEAD/OPTIONS` and skipped on non-cookie routes when an `Authorization: Bearer ...` header is present.
4. **RBAC Matrix:**

| Capability / Endpoint | `CHIEF_DOCTOR` | `DOCTOR` | `NURSE` |
| --- | :---: | :---: | :---: |
| View/Download hospital clinical records | All in hospital | Same department, `department IS NULL`, or assigned | Same department or assigned |
| Manage paramedic requests (`/paramedics/requests/*`) | Allowed | `403` | `403` |
| Manage staff accounts (`/staff/*`) | Allowed | `403` | `403` |
| View audit logs (`/audit-logs`) | Allowed | `403` | `403` |
| Self-register (`/auth/register`) | Blocked (`422`) | Allowed (public) | Allowed (public) |

### 7.2 Passwordless Paramedic Onboarding & One-Time Token Claim

#### State Machine
```mermaid
stateDiagram-v2
  [*] --> PENDING: POST /paramedics/signup
  PENDING --> PENDING: Duplicate signup (rotates claim_secret_hash)
  PENDING --> APPROVED: Admin Accept (token_claimed_at = NULL)
  PENDING --> REJECTED: Admin Reject (optional rejection_reason)
  REJECTED --> PENDING: Resubmit signup (fresh row + claim_secret)
  APPROVED --> APPROVED: 1st /paramedics/status (issues token ONCE)
  APPROVED --> REVOKED: Admin Revoke (clears access_token_hash)
  REVOKED --> [*]
```

#### End-to-End Sequence Diagram
```mermaid
sequenceDiagram
  actor P as Paramedic (Android App)
  participant API as Hospital Backend (/api/v1)
  participant DB as Neon PostgreSQL
  actor A as Hospital Admin (Web UI)

  P->>API: POST /paramedics/signup {name, email, hospital, device_id}
  API->>DB: Save row status=PENDING, claim_secret_hash=SHA256(secret)
  API-->>P: 201 {request_id, claim_secret, status: "PENDING"}
  Note over P: Stores request_id + claim_secret securely

  P->>API: POST /paramedics/status {request_id, claim_secret}
  API->>DB: Constant-time compare SHA256(claim_secret)
  API-->>P: 200 {status: "PENDING"} (no token)

  A->>API: POST /auth/login {email, password}
  API-->>A: 200 {access_token JWT, cookies}

  A->>API: GET /paramedics/requests (Bearer Admin JWT)
  API-->>A: 200 {pending_count, items: [...]}

  A->>API: POST /paramedics/requests/{request_id}/accept (Bearer Admin JWT)
  API->>DB: status=APPROVED, reviewed_by=admin.id, token_claimed_at=NULL
  API-->>A: 200 {status: "APPROVED"}

  P->>API: POST /paramedics/status {request_id, claim_secret}
  API->>DB: First claim - generate 256-bit token, store SHA-256 hash, set token_claimed_at
  API-->>P: 200 {status: "APPROVED", access_token, paramedic}
  Note over P: Persists access_token securely for offline unlock

  P->>API: POST /paramedics/status {request_id, claim_secret} (repeat)
  API-->>P: 200 {status: "APPROVED", token_already_claimed: true} (no token)

  P->>API: GET /paramedics/me (Authorization: Bearer access_token)
  API-->>P: 200 {status: "APPROVED", paramedic}

  P->>API: POST /records/ingest (Authorization: Bearer access_token, JSON note)
  API->>DB: Verify hash chain and save record with submitted_by_* fields
  API-->>P: 201 {status: "success", saved: true, record_id, verification_status}

  A->>API: POST /paramedics/requests/{request_id}/revoke
  API->>DB: status=REVOKED, access_token_hash=NULL
  API-->>A: 200 {status: "REVOKED"}

  P->>API: GET /paramedics/me or POST /records/ingest (old token)
  API-->>P: 401 {detail: "REVOKED" / invalid credentials}
```

**Security Guarantee:** Neither `claim_secret` nor `access_token` is ever stored in plaintext or encrypted reversible form in the database — only their SHA-256 hex digests exist in `paramedic_requests`. Because the raw `access_token` is generated lazily inside the first authenticated `POST /paramedics/status` claim after admin approval, exposure is strictly single-use.

### 7.3 Legacy Device Authentication (`get_current_device` / `get_ingest_principal`)
`POST /api/v1/records/ingest` uses `get_ingest_principal` (`backend/app/api/deps.py`), which checks credentials in order:
1. Extracts raw token from `X-Device-Token` header first, else `Authorization: Bearer <token>`.
2. Matches `sha256(raw_token)` against `paramedic_requests.access_token_hash`:
   - If found and `status == APPROVED` → authenticates as `ParamedicRequest` (updates `last_seen_at`).
   - If found and `status != APPROVED` → `403`.
3. Else matches `sha256(raw_token)` against `devices.token_hash` where `is_active == True`:
   - If found → authenticates as legacy `Device` (updates `last_seen_at`).
4. Otherwise → `401`.

### 7.4 Rate Limiting & Logging
- **Rate Limiting:** SlowAPI keyed by client IP (`get_remote_address`). Applied with `LOGIN_RATE_LIMIT` (default `10/minute`) to `/auth/login`, `/auth/register`, `/auth/refresh`, `/paramedics/signup`, `/paramedics/status`.
- **Logging:** Structured JSON formatter (`backend/app/core/logging.py`) emitting `timestamp`, `level`, `logger`, `message`, optional `request_id`/`actor_id`/`exception` — designed to avoid leaking PHI.
- **Unhandled Errors:** FastAPI global exception handler returns `500 {"detail": "Internal server error"}` without leaking tracebacks to clients.
- **Client IP Resolution:** Uses first entry of `X-Forwarded-For` header, falling back to `request.client.host`.

---

## 8. Complete REST API Specification

Base prefix: **`/api/v1`** · Content-Type: `application/json` (except PDF download returning `application/pdf`).

### 8.1 System & Audit (`backend/app/api/v1/system.py`)

| Method | Path | Auth | Query / Body | Response |
| --- | --- | --- | --- | --- |
| `GET` | `/health` | Public | — | `200 {status: "ok", service: "cortex-nova-hospital-api", timestamp}` |
| `GET` | `/ready` | Public | — | `200 {status: "ready", database: "connected", timestamp}` or `503` |
| `GET` | `/audit-logs` | `CHIEF_DOCTOR` JWT | `limit` (1–200, def 50), `offset` (def 0) | `200 {total, limit, offset, items: [{id, user_id, user_name, user_role, clinical_record_id, action, ip_address, details, timestamp}]}` |

### 8.2 Staff Authentication (`backend/app/api/v1/auth.py`)

| Method | Path | Auth | Rate Limit | Body / Cookies | Response / Status |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/auth/login` | Public | Yes | `{email, password}` | `200 TokenResponse` + sets `refresh_token` & `csrf_token` cookies (`401` bad creds, `403` inactive) |
| `POST` | `/auth/register` | Public | Yes | `{full_name, email, password (min 8), role: "DOCTOR"\|"NURSE", employee_id?, department?, designation?, medical_license_number?}` | `201 TokenResponse` (`409` duplicate email/emp_id, `422` if `CHIEF_DOCTOR`) |
| `POST` | `/auth/refresh` | `refresh_token` cookie + `X-CSRF-Token` | Yes | Cookies + CSRF header | `200 TokenResponse` (rotates cookies; `401` expired/reused, `403` bad CSRF) |
| `POST` | `/auth/logout` | `refresh_token` cookie + `X-CSRF-Token` | No | Cookies + CSRF header | `200 {status: "logged_out"}` + clears cookies |
| `GET` | `/auth/me` | Staff JWT | No | `Authorization: Bearer <jwt>` | `200 UserOut` |

### 8.3 Staff Management (`backend/app/api/v1/staff.py`) — All `CHIEF_DOCTOR` Only

| Method | Path | Body | Response / Status |
| --- | --- | --- | --- |
| `POST` | `/staff` | `StaffCreateRequest` | `201 UserOut` (`409` dup email/emp_id, `404` hospital not found) |
| `GET` | `/staff` | — | `200 list[UserOut]` |
| `GET` | `/staff/{staff_id}` | — | `200 UserOut` (`404` not found) |
| `PATCH` | `/staff/{staff_id}` | `StaffUpdateRequest` (all optional) | `200 UserOut` (`400` self-deactivate blocked) |
| `DELETE` | `/staff/{staff_id}` | — | `200 {status: "deactivated", staff_id}` (soft delete `is_active=false`; `400` self-deactivate blocked) |

### 8.4 Paramedic Onboarding & Approval (`backend/app/api/v1/paramedics.py`)

| Method | Path | Auth | Rate Limit | Body / Query | Response / Status |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/paramedics/signup` | Public | Yes | `{name, email, hospital, device_id?}` | `201 {request_id, claim_secret, status: "PENDING", message}` (`422` invalid email) |
| `POST` | `/paramedics/status` | `claim_secret` in body | Yes | `{request_id, claim_secret}` | `200` status (`PENDING`, `REJECTED`+`rejection_reason`, `REVOKED`, `APPROVED`+one-time `access_token` or `token_already_claimed: true`); `401` mismatch |
| `GET` | `/paramedics/me` | Paramedic Bearer (or `X-Device-Token`) | No | — | `200 {status: "APPROVED", paramedic}` (`401`/`403` if invalid or revoked) |
| `GET` | `/paramedics/requests` | `CHIEF_DOCTOR` JWT | No | `?status=PENDING\|APPROVED\|REJECTED\|REVOKED` | `200 {pending_count, total, items: ParamedicRequestOut[]}` |
| `POST` | `/paramedics/requests/{request_id}/accept` | `CHIEF_DOCTOR` JWT | No | — | `200 ParamedicRequestOut` (`404` missing, `409` not `PENDING`) |
| `POST` | `/paramedics/requests/{request_id}/reject` | `CHIEF_DOCTOR` JWT | No | `{reason?}` (optional, max 500) | `200 ParamedicRequestOut` (`404` missing, `409` not `PENDING`) |
| `POST` | `/paramedics/requests/{request_id}/revoke` | `CHIEF_DOCTOR` JWT | No | — | `200 ParamedicRequestOut` (`404` missing, `409` not `APPROVED`) |

### 8.5 Clinical Records & PDF (`backend/app/api/v1/records.py`)

| Method | Path | Auth | Headers / Query / Body | Response / Status |
| --- | --- | --- | --- | --- |
| `POST` | `/records/ingest` | Paramedic Bearer **or** Device Token | `Idempotency-Key` (optional); body: `ClinicalNoteIngest` JSON | `201 IngestResponse` (new), `200 IngestResponse` (idempotent replay), `401`/`403` auth, `409` conflict/diff payload, `422` validation |
| `GET` | `/records` | Staff JWT | `search`, `record_status`, `verification_status`, `date_from`, `date_to`, `sort_dir` (`asc\|desc`), `limit` (1–100, def 20), `offset` | `200 {total, limit, offset, stats, items: ClinicalRecordSummary[]}` (RBAC-scoped) |
| `GET` | `/records/{record_id}` | Staff JWT | — | `200 ClinicalRecordDetail` (logs `AuditAction.VIEW`; `403`/`404`) |
| `GET` | `/records/{record_id}/pdf` | Staff JWT | — | `200 application/pdf` (`Content-Disposition: attachment; filename="cortex-nova-<encounter>.pdf"`, `#` replaced with `_`; logs `AuditAction.DOWNLOAD_PDF`) |

---

## 9. Clinical Record Ingestion, Verification & PDF Pipeline

### 9.1 `ClinicalNoteIngest` Payload Contract (`backend/app/schemas/clinical_note.py`)
Configured with `extra="allow"` so forward-compatible fields are preserved verbatim inside `clinical_data` JSONB.
- **Required:** `resourceType` (non-empty string), `encounterId` (1–128 chars), `auditHash` (non-empty string; `"UNSEALED-OFFLINE"` allowed).
- **Optional Core Metadata:** `supersedes`, `timestamp` (ISO-8601), `unit`, `clinician`, `title`, `transcript`, `reviewStatus` (`PENDING \| APPROVED \| EDITED \| REJECTED`, default `PENDING`), `amendmentNote`, `chiefComplaint`, `disposition`, `recordMetadata`, `sealScope` (`"local"`), `payloadHash`, `previousHash`, `audioPath`, `audioSha256`.
- **Optional Clinical Structures:** `patient` (`name`, `patient_id`, `dob`, `age`, `age_unit`, `sex`, `weight`, `pregnancy_status`, `language`, `allergy_status`), `incident` (`incident_id`, `location`, `eta`, `transport_priority`), `entry[]` (`MedicationAdministration` / `Procedure`), `observations[]`, `vitals[]`, `alerts[]`, `allergiesStructured[]`, `allergyMedicationConflicts[]`, `historicalContext[]`, `handoverSummary` (`SAMPLE` / `MIST`), `warnings[]`.
- **Stripped on Storage:** `pdfDocument` is popped before saving to `clinical_data`.
- **Derived Columns:**
  - `root_encounter_id`: prefix of `encounterId` before `#` (e.g., `LOC-123#v2` → `LOC-123`).
  - `patient_reference`: `patient.patient_id`, else `patient.name`, else `None`.
  - `submitted_by_*`: populated from authenticated `ParamedicRequest` (`None` for legacy `Device` tokens).
  - `hospital_id`: `device.hospital_id`, or `paramedic.hospital_id` (falling back to first hospital in DB, creating one if none exist).

### 9.2 Deduplication & Idempotency (`backend/app/services/ingestion.py`)
1. `effective_idem_key = Idempotency-Key header || encounterId`.
2. `request_hash = SHA-256(canonical_json(raw_payload))`.
3. **For legacy `Device` principals:** checks `idempotency_keys(device_id, idempotency_key)`:
   - Same `request_hash` → returns stored `response_body` with `200 OK`.
   - Different `request_hash` → `409 Conflict`.
4. **For both `Device` and `ParamedicRequest` principals:** checks `clinical_records(hospital_id, encounter_id)`:
   - Same `SHA-256(canonical_json(existing.clinical_data))` → returns `200 OK` idempotent replay.
   - Different payload → `409 Conflict` (instructing caller to submit amendment `#vN`).

### 9.3 SHA-256 v2 Hash-Chain Verification (`backend/app/services/hash_verifier.py`)
Matches `localLedger.ts` and `edge_server/ledger.py` byte-for-byte:
- `canonical_json(obj)` = `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`
- `GENESIS_HASH` = `"0" * 64`
- **Payload Hash Reconstruction:** Copy `raw_payload`, remove transient keys (`id`, `payloadHash`, `previousHash`, `pdfDocument`), set `auditHash = ""`, default `sealScope = "local"`, compute `SHA-256(canonical_json(core_payload))`.
- **Block Hash v2:**
  ```text
  SHA-256(canonical_json(["v2", encounterId, timestamp, unit, clinician, title, transcript, payload_hash, previous_hash]))
  ```
  (Defaults when missing: `unit="Medic 1"`, `clinician="Field Paramedic"`, `title="Clinical handover note"`, empty strings for others.)

| Condition | `verification_status` |
| --- | --- |
| `auditHash` missing or `"UNSEALED-OFFLINE"` | `UNVERIFIED` |
| `payloadHash` provided and mismatch | `MISMATCH` |
| `previousHash` missing | `UNVERIFIED` |
| Recomputed block hash ≠ `auditHash` | `MISMATCH` |
| Block valid & `previousHash == GENESIS_HASH` | `VERIFIED` |
| Block valid & matches device's last `block_hash` | `VERIFIED` |
| Block valid & predecessor missing or differs from last synced block | `PARTIAL_CHAIN` |

*(Note: Chain continuity against the last synced block is currently queried by `source_device_id`; paramedic-token uploads without `source_device_id` verify `GENESIS_HASH` as `VERIFIED` and subsequent blocks as `PARTIAL_CHAIN` unless linked.)*

### 9.4 ReportLab PDF Generation (`backend/app/services/pdf_generator.py`)
Generates a letter-sized PDF in memory without mutating `clinical_data`, including sections (rendered conditionally if present):
1. Hospital Header (`hospital_name`, `hospital_code`, `address`, `contact_number`)
2. Encounter & Audit Summary Table (includes **Submitted By** & **Paramedic Hospital** when `submitted_by_name` or `submitted_by_hospital` is present)
3. Patient Information
4. Incident & Clinical Summary
5. Emergency Alerts & Safety Warnings (red alert styling)
6. Vital Signs table
7. Allergies table
8. Medications Administered & Procedures tables
9. Clinical Observations table
10. Clinical Handover Summary (`SAMPLE` / `MIST`)
11. Medical History & Context
12. Original Clinical Transcript
13. Audit & Cryptographic Verification Reference (`payload_hash`, `block_hash`, `previous_hash`)

---

## 10. Frontend Architecture (`frontend/src/`)

### 10.1 Provider Hierarchy & API Client
- `BrowserRouter` → `ConnectivityProvider` → `AuthProvider` → `ProtectedRoutes`
- **`api/client.ts`:**
  - Base URL: `/api/v1` (relative — works identically via Vite proxy in dev and Vercel rewrites in prod).
  - Keeps `accessToken` strictly in module memory (never `localStorage`).
  - Sends `credentials: 'include'` and attaches `Authorization: Bearer <token>` + `X-CSRF-Token` (read from `csrf_token` cookie) on mutating requests.
  - Deduplicates concurrent token refreshes via a shared `refreshPromise` mutex; auto-retries once on `401` (except `/auth/login`).
  - `downloadRecordPdfBlob(recordId)` fetches `/records/{id}/pdf` with Bearer token and 401 refresh retry.
- **`ConnectivityContext.tsx`:**
  - Polls `/api/v1/health` and `/api/v1/ready` every **12 seconds** plus browser `online`/`offline` events.
  - Shows topbar badges (`ONLINE`/`OFFLINE`, `DB: Connected`/`Unavailable`), displays blocking modal when API is unreachable, and shows a 5-second reconnection banner on recovery.

### 10.2 Routes & Navigation

| Path | Component | Sidebar Link | Access Rule | Key Behavior |
| --- | --- | --- | --- | --- |
| *(unauthenticated)* | `LoginPage` | — | Public | **Hospital Server** Admin Login (`Admin`, `Pass`, `Submit`) |
| `/` | `DashboardPage` | **Clinical Record** | Any active staff | KPI stats, search, review/verification filters, date filter, sort, pagination (15/page) |
| `/records/:recordId` | `RecordDetailPage` | *(linked from table)* | RBAC-scoped | Full clinical view, submitting paramedic banner (`name`, `email`, `hospital`), Print View, Download PDF |
| `/manage-users` | `ManageUsersPage` | **Manage Users** (with live pending badge) | `CHIEF_DOCTOR` | **New Request** table (auto-refresh 8s, optional reason, `Reject ✗` / `Accept ✓`) + **Approved** (`Revoke`), **Rejected**, **Revoked** tabs |
| `/staff` | `StaffManagementPage` | *(not in sidebar)* | `CHIEF_DOCTOR` | Direct URL access for staff CRUD |
| `/audit-logs` | `AuditLogsPage` | *(not in sidebar)* | `CHIEF_DOCTOR` | Direct URL access for audit trail |

- Sidebar pending badge in `Layout.tsx` polls `GET /api/v1/paramedics/requests?status=PENDING` every **10 seconds** for `CHIEF_DOCTOR`.

---

## 11. Android / External Client Integration Methods

Two client integration specs exist in this repository:

| Aspect | **New Passwordless Flow** (`ANDROID_API_CONTRACT.md`) | **Legacy Device Queue** (`client-integration/serverQueue.ts`) |
| --- | --- | --- |
| **Enrollment** | `POST /api/v1/paramedics/signup` → Admin Accept → `POST /api/v1/paramedics/status` | Pre-seeded or admin-inserted `devices` row |
| **Ingest Header** | `Authorization: Bearer <access_token>` | `X-Device-Token: <device_token>` |
| **Revocation Check** | `GET /api/v1/paramedics/me` (stay unlocked offline if unreachable) | Toggle `devices.is_active` |
| **On-Device Storage** | EncryptedSharedPreferences / Android Keystore (`request_id`, `claim_secret`, `access_token`) | `secureStorage.ts` (`server-device-token-v1`, `server-queue-v1`) + `AsyncStorage` (`server-endpoint-v1`) |
| **Record Deduplication** | `Idempotency-Key` header + `(hospital_id, encounter_id)` + payload hash | `Idempotency-Key: encounterId` + `idempotency_keys` table |
| **Amendment Handling** | Preserve `#v2`, `#v3` in `encounterId` to match sealed `blockHash` | Same (`item.payload.encounterId \|\| item.id`) |
| **Save Confirmation** | `201` / `200` + `{saved: true, status: "success", encounter_id, encounterId}` | Checked via `isSaveConfirmed()` |
| **Attribution** | Auto-attaches `submitted_by_id/name/email/hospital` | `submitted_by_*` left `NULL`; `source_device_id` populated |

---

## 12. Audit Logging (`record_access_logs`)

Every significant state change or record access writes a row to `record_access_logs`:

| `AuditAction` | Trigger Location | Notable `details` JSON |
| --- | --- | --- |
| `LOGIN` | `POST /auth/login` | `{"role": "..."}` |
| `LOGOUT` | `POST /auth/logout` | `null` |
| `STAFF_UPDATE` | `/auth/register`, `/staff` CRUD, `/paramedics/requests/{id}/{accept\|reject\|revoke}` | `{"operation": "self_register\|create\|update\|deactivate\|accept_paramedic\|reject_paramedic\|revoke_paramedic", ...}` |
| `INGEST` | `POST /records/ingest` (new records) | `{"actor": "...", "submitted_by_name": "...", "verification_status": "..."}` |
| `VIEW` | `GET /records/{record_id}` | `{"encounter_id": "..."}` |
| `DOWNLOAD_PDF` | `GET /records/{record_id}/pdf` | `{"encounter_id": "..."}` |

---

## 13. Automated Test Suite (`backend/tests/`)

All tests run against isolated **in-memory SQLite** (`StaticPool`) seeded by `seed_development_data`, with `LOGIN_RATE_LIMIT=1000/minute` and `ENVIRONMENT=test`:

| File | Tests Covered |
| --- | --- |
| `test_system.py` | `/api/v1/health` and `/api/v1/ready` DB check |
| `test_auth_rbac.py` | All-role login/`/me`, invalid login (`401`), refresh rotation + CSRF (`403`), logout, RBAC enforcement on `/staff` & `/audit-logs`, public doctor registration, duplicate email (`409`), privilege escalation block (`CHIEF_DOCTOR` → `422`) |
| `test_ingestion.py` | SHA-256 v2 verified genesis + chained record, idempotent replay (`200`), payload conflict (`409`), tamper detection (`MISMATCH`), auth/validation (`401`/`422`), list/detail filtering |
| `test_pdf.py` | Unauthenticated PDF blocked (`401`), authenticated PDF returns `%PDF-` binary with `application/pdf` |
| `test_paramedic_onboarding.py` | Full lifecycle: invalid/valid admin login, signup + duplicate rotation, wrong `claim_secret` (`401`), pending status (no token), unapproved ingest blocked (`401`), accept → one-time claim → second claim blocks re-exposure → `/me` → ingest + dedupe + `submitted_by_*` + PDF → revoke invalidates `/me` and ingest; reject + reason + resubmit |

Run locally:
```powershell
backend\.venv\Scripts\python.exe -m pytest backend/tests -q
npm.cmd --prefix frontend run build
```

---

## 14. Known Implementation Nuances & Extension Points

When generating docs, diagrams, or proposing enhancements, note these verified repository details:
1. **Admin Management Endpoints & CSRF:** `/paramedics/requests/{id}/{accept,reject,revoke}` enforce `require_roles(UserRole.CHIEF_DOCTOR)` via Bearer JWT (they do not add `verify_csrf`, which is consistent with header-based Bearer auth).
2. **Idempotency Table Scope:** `idempotency_keys` requires a non-null `device_id` FK (`devices.id`), so `ParamedicRequest`-authenticated uploads rely on the `(hospital_id, encounter_id)` unique constraint + `canonical_json` payload hash comparison in `ingestion.py`. Both still return `200` on identical replay and `409` on mismatch.
3. **Paramedic Chain Continuity Query:** `ingestion.py` queries `last_device_record` by `source_device_id`, so paramedic-token uploads link cleanly at `GENESIS_HASH` (`VERIFIED`) and yield `PARTIAL_CHAIN` for subsequent blocks until linked by `submitted_by_id` or `device_id`.
4. **Legacy Routes Retained:** `POST /api/v1/auth/register`, `StaffManagementPage.tsx` (`/staff`), and `AuditLogsPage.tsx` (`/audit-logs`) remain implemented and functional even though the simplified UI focuses on `LoginPage` (Admin only) and sidebar links `Clinical Record` + `Manage Users`.
5. **Email Validation Without Extra Package:** `backend/app/schemas/paramedic.py` validates emails with a Pydantic `@field_validator` instead of `EmailStr` so `email-validator` is not required in `backend/.venv`.
6. **Hardcoded Default Department:** Newly ingested records currently set `department = "Emergency Medicine"`.
7. **Token Expiry:** Paramedic opaque bearer tokens do **not** expire automatically; they remain valid until revoked via `POST /api/v1/paramedics/requests/{request_id}/revoke` (designed for offline-first ambulance reliability).
8. **Hospital Matching on Paramedic Signup:** `POST /paramedics/signup` performs a case-insensitive exact match (`Hospital.hospital_name.ilike(...)`). If no match exists, `hospital_id` stays `NULL` until `accept`, where it falls back to the approving admin's `assigned_hospital_id` while preserving the free-text `hospital` string submitted by the paramedic.
