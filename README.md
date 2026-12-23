# Krikbuzz Live

> Every ball. Every moment.

Krikbuzz Live is a real-time cricket match centre with AI-enriched commentary, over predictions, fan chat, and grounded match Q&A. Built with React, TypeScript, Tailwind CSS, FastAPI, SQLAlchemy, Alembic, and PostgreSQL.

**Core principle:** The live match data stored in PostgreSQL is the single source of truth. AI enriches the experience but never controls or fabricates match statistics.

## Current Status — Day 1 Foundation

This repository is currently at **Day 1** (foundation phase):
- Repository structure and environment templates initialized
- FastAPI backend scaffolded with SQLAlchemy + Alembic + PostgreSQL configuration and `GET /api/health`
- React + TypeScript + Vite + Tailwind CSS frontend initialized with React Router and TanStack Query
- Krikbuzz design tokens and reusable UI primitives
- Initial responsive Match Centre UI shell (desktop top/sidebar navigation + supporting panel, mobile bottom navigation)

Features intentionally **not yet implemented** (scheduled for upcoming phases):
- Authentication & role-based access control
- Match simulator & ball-by-ball engine
- WebSocket live streaming & replay
- Predictions & leaderboard
- Fan chat, rate limiting & moderation
- AI commentary & grounded Ask the Match

## Repository Structure

```text
KrikBuzz/
├── backend/
│   ├── alembic/                 # Alembic migration environment
│   ├── app/
│   │   ├── api/                 # FastAPI route modules
│   │   │   ├── routes/
│   │   │   │   └── health.py    # GET /api/health
│   │   │   └── router.py
│   │   ├── core/                # Settings and database session
│   │   │   ├── config.py
│   │   │   └── database.py
│   │   ├── models/              # SQLAlchemy ORM Base (models added in Phase 2)
│   │   ├── schemas/             # Pydantic response schemas
│   │   └── main.py              # FastAPI application factory
│   ├── tests/
│   │   └── test_health.py
│   ├── alembic.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── layout/          # AppShell, Sidebar, TopBar, MobileNav
│   │   │   ├── match/           # ScoreboardShell, SectionPlaceholder
│   │   │   └── ui/              # Badge, Button, Card, EmptyState, LiveIndicator, etc.
│   │   ├── lib/                 # API client & helpers
│   │   ├── pages/               # Route views for all 7 product sections
│   │   ├── App.tsx
│   │   ├── index.css            # Design tokens & Tailwind CSS theme
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── docker-compose.yml           # Local PostgreSQL 16 service
├── .env.example
└── README.md
```

## Architecture Overview

```mermaid
flowchart LR
    Browser["React + TypeScript (Vite)\nTailwind CSS + TanStack Query"] -->|REST /api/*| FastAPI["FastAPI Backend\nSQLAlchemy + Pydantic"]
    FastAPI --> Postgres["PostgreSQL 16\n(Alembic Migrations)"]
    FastAPI -.->|Planned: Phase 3| WS["WebSocket\n/ws?matchId&since"]
    FastAPI -.->|Planned: Phase 6| AI["AI Service Layer\n(Gemini / Fallback)"]
```

## Local Development

### Prerequisites
- Python 3.12+ (tested locally with Python 3.15)
- Node.js 20+ and npm
- Docker Desktop (optional, for local PostgreSQL 16)

### 1. Environment Variables
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```

### 2. Database (PostgreSQL)
Start PostgreSQL via Docker Compose:
```powershell
docker compose up -d postgres
```

### 3. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Health check: `GET http://localhost:8000/api/health` → `{"status":"ok"}`

Run backend tests:
```powershell
pytest
```

Run Alembic migrations (once Phase 2 models are added):
```powershell
alembic upgrade head
```

### 4. Frontend
```powershell
cd frontend
npm install
npm run dev
```
The Vite dev server runs at `http://localhost:5173` and proxies `/api` requests to `http://localhost:8000`.

Build and type-check:
```powershell
npm run build
```

## Known Limitations (Day 1)
- No live match data, simulator, WebSocket stream, or authentication exists yet.
- The Match Centre UI displays honest foundation/awaiting-feed states rather than fabricated scores.
- Alembic environment is configured, with migrations pending Phase 2 ORM models.
