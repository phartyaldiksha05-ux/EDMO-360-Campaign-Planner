# EDMO 360 – Campaign Planner

A production-style university enrollment marketing campaign planner built for **Connected University** as part of the EDMO SDE Intern Assignment.

Plan event briefs, generate multi-channel budget recommendations, draft and edit marketing copy, enforce strict server-side compliance validation, simulate campaign launches, manage onboarding access requests, and review a complete audit trail.

---

## Architecture

EDMO 360 uses a clean **layered monolithic architecture** so every responsibility is isolated and easy to maintain:

```mermaid
flowchart LR
    Browser["Browser (Bootstrap 5 + Vanilla JS)"] -->|HTML / JSON + CSRF Header| Routes["FastAPI Routes (API & Jinja2 Pages)"]
    Routes -->|Session Cookie + Role Check| Auth["Auth, Sessions & RBAC"]
    Routes --> Services["Business Logic Services"]
    Services --> Gen["ContentGenerator Interface"]
    Gen --> Tpl["TemplateGenerator (Default, Offline)"]
    Gen --> LLM["LLMGenerator (Optional, Env Key)"]
    Services --> Val["Server-Side Content Validator"]
    Services --> Audit["Audit Log Service"]
    Services --> ORM["SQLAlchemy 2.0 Models"]
    ORM --> DB[("SQLite (Dev/Tests) / Neon PostgreSQL (Prod)")]
```

### Technology Decisions
- **FastAPI + Pydantic**: Automatic request validation, clean OpenAPI docs (`/docs`), and explicit HTTP status codes (`400`, `401`, `403`, `404`, `409`, `422`).
- **SQLAlchemy 2.0 (SQLite + Neon PostgreSQL)**: SQLite is used for zero-setup local development and isolated automated tests, while **Neon PostgreSQL** provides persistent database storage for the deployed production application on Render. SQLAlchemy supports both seamlessly through the `DATABASE_URL` environment variable.
- **Jinja2 + Bootstrap 5 + Vanilla JS**: Fast, responsive SaaS interface with zero Node/npm build pipeline.
- **Python built-in `hashlib.scrypt` + DB-backed opaque sessions**: Strong salted password hashing and instant server-side logout invalidation with zero brittle C-extension dependencies.
- **Strategy Pattern for Content Generation**: Both `TemplateContentGenerator` (offline default) and `LLMContentGenerator` (optional OpenAI-compatible HTTP API) implement the same `ContentGenerator` ABC.

---

## Key Features Implemented

| Module | Capabilities |
| --- | --- |
| **Auth, RBAC & Request Access** | Salted `scrypt` login, HttpOnly `SameSite=Lax` DB sessions, `X-CSRF-Token` protection on mutating endpoints, Marketing User vs. Admissions Advisor (HTTP `403`), public Request Access form (`extra="forbid"` blocks self-assigned roles), admin approval/rejection queue defaulting to least-privilege `admissions_advisor`. |
| **1. Event Brief** | Full CRUD for all 8 required fields (event type, program, title, date, time, audience, registration goal, USD paid budget) with frontend + backend validation. |
| **2. Campaign Recommendations** | Generates 4–6 tailored recommendations across Meta Ads, LinkedIn Ads, Google Search, Retargeting, Organic Social Media, and Email Marketing. Paid estimates use `Budget / CPR` (configurable in `.env`). Organic & Email enforce `$0.00` paid spend with documented baseline estimates. Live selection, editable budgets, budget cap enforcement, goal progress bars, and plan approval (resets to `draft` on edits). |
| **3. Content Studio** | Generates channel-specific ad copy for every selected campaign, 1 landing page, and 1 registration form (with email consent checkbox). Supports View, Edit, Save, Regenerate (rotating variants), Validate, and Approve. Editing or regenerating an approved asset resets it to `draft`. |
| **4. Content Validation** | Enforced server-side on approval (HTTP `422`) and re-checked at launch: Google Search headline `≤ 30` chars, Google Search description `≤ 90` chars, blocks admission/outcome guarantee phrases, and requires an email-consent checkbox on the registration form. |
| **5. Launch Center** | Simulated launch only after all 6 gates pass (not yet launched, plan approved, selected campaigns within USD budget, all required assets generated, every asset approved, zero validation errors). Confirmation modal, immutable `launch_records`/`launch_items` snapshot, DB `UNIQUE` constraint prevents double launch (`409`). |
| **6. Audit Logs** | Filterable history tracking actor identity (from server-side session, never client-supplied), action, entity, summary, and UTC timestamp for brief edits, campaign edits, plan approvals, asset edits/regenerations/approvals, simulated launches, and access request decisions. |

---

## Data Model

1. `users` — Account credentials (`scrypt` hash), role (`marketing_user` | `admissions_advisor`), active status.
2. `user_sessions` — Hashed opaque session tokens (`SHA-256`), per-session CSRF token, expiry timestamp.
3. `access_requests` — Public onboarding requests (`pending` | `approved` | `rejected`), admin-assigned role, reviewer & timestamp.
4. `event_briefs` — Event details, USD budget, goal, `plan_status` (`draft` | `approved` | `launched`), approval metadata.
5. `campaign_recommendations` — Tailored channels, `is_paid`, `is_selected`, `cost_per_registration`, editable `budget`, `estimated_registrations`, `estimate_note`.
6. `assets` — Structured JSON content (`ad_copy`, `landing_page`, `registration_form`), `status`, `variant_index`, `generator_used`, validation results.
7. `launch_records` & `launch_items` — Immutable launch receipt with `UNIQUE(event_brief_id)` preventing duplicate launches at the DB level.
8. `audit_logs` — Immutable event log tied to `user_id` (nullable only for public `SUBMIT_ACCESS_REQUEST` submissions).

---

## Quick Start (5 Commands)

Run these five steps in **Windows PowerShell** from inside the project directory:

1. Create the virtual environment:
   ```powershell
   python -m venv .venv
   ```

2. Install dependencies:
   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Copy the environment template (then set your own local passwords in `.env`):
   ```powershell
   Copy-Item .env.example .env
   ```

4. Seed the two fictional Connected University demo accounts:
   ```powershell
   .\.venv\Scripts\python.exe scripts\seed.py
   ```

5. Start the application:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

Open `http://127.0.0.1:8000` in your browser. Interactive API docs are available at `http://127.0.0.1:8000/docs`.

### Demo Login Accounts
Set these in your local `.env` (never committed to Git):
- **Marketing User** (`marketing.lead@connected.example.edu`) — Full access to Event Briefs, Campaigns, Content Studio, Launch Center, Access Requests, and Audit Log.
- **Admissions Advisor** (`admissions.advisor@connected.example.edu`) — Restricted role; redirected to HTTP `403` Access Restricted and receives HTTP `403` on all protected planner APIs.

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Tests run against isolated temporary SQLite databases via `tmp_path` so your local development database is never modified. Coverage includes authentication, password hashing, session expiry, CSRF, RBAC (`401`/`403`), Request Access workflows, Event Brief validation, CPR math, zero-budget Organic/Email rules, budget caps, approval resets, Content Studio generation/editing, Google 30/90 limits, promise phrase blocking, email consent enforcement, optional LLM fallback, launch gates, duplicate launch prevention, and audit logging.

---

## Production Deployment (Render + Neon PostgreSQL)

The production application is deployed as a **Render Free Web Service** backed by **Neon PostgreSQL** for persistent storage:

1. Push the repository to GitHub (`.env` and local `data/` SQLite files are excluded by `.gitignore`).
2. Create a PostgreSQL database on **Neon** and copy its connection string.
3. Create a **Free Web Service** on **Render** connected to the GitHub repository with:
   - **Build Command:**
     ```bash
     pip install -r requirements.txt && python scripts/seed.py
     ```
   - **Start Command:**
     ```bash
     uvicorn app.main:app --host 0.0.0.0 --port $PORT
     ```
4. Configure the following **Render Environment Variables** (never commit real values to Git):
   - `APP_ENV=production`
   - `DATABASE_URL` — your Neon PostgreSQL connection string
   - `SESSION_SECRET` — a long, randomly generated secret value
   - `COOKIE_SECURE=true`
   - `DEMO_MARKETING_EMAIL` / `DEMO_MARKETING_PASSWORD` — fictional Marketing User demo credentials
   - `DEMO_ADVISOR_EMAIL` / `DEMO_ADVISOR_PASSWORD` — fictional Admissions Advisor demo credentials
   - *(Optional)* `LLM_PROVIDER=llm`, `LLM_API_KEY`, `LLM_API_URL`, and `LLM_MODEL` to enable the OpenAI-compatible LLM provider instead of the default offline template generator.
5. Deploy the service and verify `/api/health` returns `{"status": "ok"}`.

---

## What Should Be Improved Next
- Replace the one-time temporary password modal on Access Request approval with a signed, expiring email invite/password-reset link.
- Add Alembic database migrations for structured schema evolution as the app grows.
- Add login rate limiting and account lockout protection against brute-force attempts.
- Add connection pooling tuning and read scaling as production Neon PostgreSQL traffic grows.
- Add automated end-to-end Playwright tests in CI alongside the Pytest API/service suite.

## How AI Coding Tools Were Used
- AI coding assistance was used iteratively in structured phases (architecture blueprint → auth/RBAC → brief & campaigns → UI redesign → Request Access → Content Studio → Launch Center & Audit Logs) to scaffold modular FastAPI code, Jinja2/Bootstrap 5 templates, and Pytest tests.
- All code, security checks, validation rules, and UI layouts were verified through automated Pytest runs, live HTTP checks, and headless Chrome screenshot inspection.
