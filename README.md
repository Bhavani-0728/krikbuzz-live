# Krikbuzz Live

> Every ball. Every moment.

Krikbuzz Live is a real-time cricket match centre with AI-enriched commentary, over predictions, fan chat, and grounded match Q&A. Built with React, TypeScript, Tailwind CSS, FastAPI, SQLAlchemy, Alembic, and PostgreSQL (Supabase).

**Core principle:** The live match data stored in PostgreSQL is the single source of truth. AI enriches the experience but never controls or fabricates match statistics.

## Current Status — Day 2 Complete

- **Day 1:** Repository structure, FastAPI + SQLAlchemy + Alembic setup, React + Vite + Tailwind CSS frontend shell, design tokens, and reusable UI primitives.
- **Day 2:**
  - SQLAlchemy ORM models (`User`, `Match`, `Ball`) with constraints, indexes, and timestamps
  - Initial Alembic migration (`427484fb9ca2`) applied to Supabase PostgreSQL
  - Bcrypt password hashing and JWT bearer authentication (`POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/auth/me`)
  - Backend-enforced RBAC (`FAN` and `ADMIN`), with public signup forced to `FAN` and controlled admin seeding script
  - Foundational match APIs (`GET /api/health`, `GET /api/matches`, `GET /api/matches/{id}/balls?since={seq}`)
  - Idempotent simulated `demo` match metadata seed script (no fake balls)
  - Automated pytest suite covering auth, hashing, RBAC, matches, ball ordering, and restart persistence

**Deferred to upcoming phases:**
- Day 3: Live match simulator, WebSocket `/ws?matchId=<id>&since=<seq>` streaming, and replay-to-live handoff
- Phase 5: Predictions, leaderboard, fan chat, rate limiting, and moderation
- Phase 6: AI commentary and grounded Ask the Match

## Environment Variables

Configure these in the root `.env` (or `backend/.env`):

| Variable | Required | Description |
| --- | --- | --- |
| `DATABASE_URL` | Yes | PostgreSQL connection URI (Supabase Session Pooler with `?sslmode=require` recommended) |
| `JWT_SECRET_KEY` | Yes (for auth) | Strong random signing secret (minimum 16 characters). Generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `JWT_ALGORITHM` | No | Default `HS256` (`HS256`, `HS384`, or `HS512`) |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | No | Default `60` |
| `CORS_ORIGINS` | No | Comma-separated origins (default `http://localhost:5173,http://127.0.0.1:5173`) |
| `API_PREFIX` | No | Default `/api` |
| `VITE_API_BASE_URL` | No | Frontend API base (default `/api`) |

Never commit `.env` or hardcode secrets in source code.

## Project Setup & Running

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Apply database migrations:
```powershell
alembic upgrade head
```

Seed the simulated `demo` match metadata (idempotent, does not fabricate balls):
```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo_match
```

Create or promote an `ADMIN` account (development-only, reads credentials strictly from env vars):
```powershell
$env:ADMIN_EMAIL="admin@example.com"
$env:ADMIN_PASSWORD="your-strong-password"
.\.venv\Scripts\python.exe -m scripts.seed_admin
```

Start the backend server:
```powershell
uvicorn app.main:app --reload --port 8000
```

Run automated tests:
```powershell
pytest
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

## Database Schema (Revision `427484fb9ca2`)

- **`users`**: `id` (PK), `name`, `email` (unique, indexed `ix_users_email`), `hashed_password`, `role` (`FAN` | `ADMIN`), `created_at`
- **`matches`**: `id` (PK string, e.g. `demo`), `title`, `team_a`, `team_b`, `batting_team`, `bowling_team`, `status` (`UPCOMING` | `LIVE` | `INNINGS_BREAK` | `COMPLETED`, indexed `ix_matches_status`), `current_innings` (`1` | `2`), `total_overs`, `target`, `is_simulated`, `metadata` (JSON), `created_at`, `updated_at`
- **`balls`**: `id` (PK), `match_id` (FK → `matches.id` ON DELETE CASCADE), `innings`, `over_number`, `ball_number`, `seq` (unique with `match_id`: `uq_balls_match_seq`), `batter`, `bowler`, `runs`, `extras`, `extra_type`, `total_runs`, `is_legal`, `is_wicket`, `wickets` (JSON), `commentary`, `commentary_source`, `created_at`
  - Indexes: `ix_balls_match_seq (match_id, seq)`, `ix_balls_match_innings_over (match_id, innings, over_number)`

## API Endpoints (Day 2)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Returns `{"status": "ok"}` |
| `POST` | `/api/auth/signup` | Public | Creates a `FAN` account (`name`, `email`, `password`). Returns `201` with `{"token", "user"}`. Rejects duplicate emails with `409`. |
| `POST` | `/api/auth/login` | Public | Validates credentials (`email`, `password`). Returns `200` with `{"token", "user"}`. Returns `401` on invalid credentials. |
| `GET` | `/api/auth/me` | Bearer | Returns the authenticated user's safe profile (never includes `hashed_password`). |
| `GET` | `/api/auth/admin-check` | Bearer (`ADMIN`) | Verification endpoint enforcing server-side `ADMIN` role (`403` for `FAN`, `401` unauthenticated). |
| `GET` | `/api/matches` | Public | Lists persisted matches (`{"matches": [...]}`). |
| `GET` | `/api/matches/{id}/balls?since={seq}` | Public | Returns deliveries with `seq > since` in ascending `seq` order (`{"balls": [...]}`). Returns `404` for unknown match ID. |

## Known Limitations
- `JWT_SECRET_KEY` must be added to your local `.env` before calling `/api/auth/signup` or `/api/auth/login` against the live server.
- No WebSocket stream, ball simulator, predictions, chat, or AI features are implemented yet (scheduled for Day 3+).
- Automated tests run against an isolated file-backed SQLite database to avoid mutating the live Supabase database; schema migration and `demo` match seeding were executed and verified directly against Supabase PostgreSQL 17.12.
