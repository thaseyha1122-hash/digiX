# DigiX AI Studio

**By DigitX Technology** — *Create. Translate. Automate.*

An original, modular AI Video Production & Automation Studio for Windows desktop (Tauri v2) and web (React + FastAPI). Built with strong support for **Khmer** and **English**.

## Monorepo Structure

- `apps/web/` — React 19 + TypeScript + Vite + Tailwind CSS v4 frontend
- `apps/desktop/` — Tauri v2 + Rust desktop shell
- `apps/admin/` — Admin dashboard (planned Phase 9/10)
- `services/api/` — FastAPI + Pydantic + SQLAlchemy backend (SQLite dev / PostgreSQL prod)
- `services/{ai-worker,media-worker,agent-worker}/` — Background workers (planned Phases 2–8)
- `packages/{ui,shared,types,api-client}/` — Shared design system, constants, types, and API client
- `engine/{video,audio,subtitles,translation,dubbing,rendering}/` — Core domain processing modules
- `docs/architecture/` — System architecture, database schema, API design, and roadmap

## Quick Start (Phase 1 — Foundation)

### 1. Backend API (FastAPI + uv)
```powershell
cd services\api
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
API docs: `http://127.0.0.1:8000/docs`

### 2. Web Frontend (React + Vite)
```powershell
npm install
npm run dev:web
```
Web app: `http://localhost:5173`

### 3. Tests
```powershell
npm run test:api
npm run build:web
```

## Documentation
- [System Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Database Schema](docs/architecture/DATABASE_SCHEMA.md)
- [API Design](docs/architecture/API_DESIGN.md)
- [Development Roadmap](docs/architecture/DEVELOPMENT_ROADMAP.md)
