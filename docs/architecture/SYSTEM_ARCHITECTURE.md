# DigiX AI Studio — System Architecture

**Company:** DigitX Technology  
**Product:** DigiX AI Studio  
**Tagline:** *Create. Translate. Automate.*  
**Phase Status:** Phase 1 (Foundation)

---

## 1. Architectural Principles

1. **Original & Independent:** Built from scratch with original branding, architecture, API contracts, UI design system, and subscription/entitlement model.
2. **Modular Provider Adapters:** Every AI capability (STT, LLM translation, TTS, stem separation, image/video generation) sits behind a pluggable adapter interface. No single provider is mandatory.
3. **Shared Contracts:** TypeScript types (`@digix/types`), API client (`@digix/api-client`), and UI primitives (`@digix/ui`) are shared between Web, Desktop, and Admin apps.
4. **Desktop vs. Web Separation:**
   - **Web App (`apps/web`):** Talks exclusively to FastAPI (`services/api`) via HTTPS + WebSockets. No local filesystem exposure.
   - **Desktop App (`apps/desktop`):** Wraps the same React UI in **Tauri v2** (Rust + WebView2). Desktop-specific capabilities (secure file pickers, OS keyring credential storage, GPU detection, local FFmpeg execution) are isolated behind a platform adapter interface and strict Tauri commands—never unrestricted shell execution.
5. **Human-in-the-Loop Safety:** AI agents use explicit state machines (`PENDING` → `RUNNING` → `WAITING_FOR_APPROVAL` → `COMPLETED` | `FAILED` | `CANCELLED`) and require approval before publishing content, spending paid API credits, or executing external actions.

---

## 2. High-Level Topology

```mermaid
flowchart TB
  subgraph Clients
    WEB["Web App (React + Vite + Tailwind v4)"]
    DSK["Desktop App (Tauri v2 + Rust + WebView2)"]
    ADM["Admin Dashboard"]
  end

  subgraph SharedPackages["Shared Packages"]
    UI["@digix/ui (Design System)"]
    TYPES["@digix/types (DTOs & Contracts)"]
    CLIENT["@digix/api-client (HTTP + WS)"]
    SHARED["@digix/shared (Constants & Utils)"]
  end

  subgraph Backend["Backend Services"]
    API["services/api (FastAPI + Pydantic + SQLAlchemy)"]
    WS["WebSocket Hub (Real-Time Job Updates)"]
    AIW["services/ai-worker (STT, Translation, TTS, Agents)"]
    MDW["services/media-worker (FFmpeg, FFprobe, Demucs)"]
    AGW["services/agent-worker (Workflow DAG Execution)"]
  end

  subgraph Data["Data & Storage"]
    PG[("PostgreSQL (prod) / SQLite (dev/local)")]
    RD[("Redis (Job Queue & Pub/Sub)")]
    OBJ[("Object Storage (S3 / Cloudflare R2 / Local)")]
  end

  WEB --> CLIENT
  DSK --> CLIENT
  ADM --> CLIENT
  WEB --> UI
  DSK --> UI
  CLIENT --> API
  CLIENT --> WS
  API --> PG
  API --> RD
  API --> OBJ
  AIW --> RD
  MDW --> RD
  AGW --> RD
  AIW --> OBJ
  MDW --> OBJ
```

---

## 3. Monorepo Layout

| Directory | Purpose |
| --- | --- |
| `apps/web/` | Primary React + TypeScript + Vite web application |
| `apps/desktop/` | Tauri v2 Windows desktop shell hosting the shared frontend |
| `apps/admin/` | Separate administration dashboard (planned Phase 9/10) |
| `services/api/` | FastAPI REST + WebSocket API server |
| `services/ai-worker/` | Background worker for transcription, translation, TTS, and AI generation |
| `services/media-worker/` | Background worker for FFmpeg, FFprobe, subtitle burn-in, and stem separation |
| `services/agent-worker/` | Background worker for multi-step agents and workflow DAG execution |
| `packages/ui/` | Shared dark/light design system, tokens, and React components |
| `packages/types/` | Shared TypeScript interfaces synced with FastAPI Pydantic schemas |
| `packages/api-client/` | Typed HTTP client and WebSocket helper |
| `packages/shared/` | Shared constants (navigation, languages, statuses) and pure helpers |
| `engine/` | Core domain engines (`video`, `audio`, `subtitles`, `translation`, `dubbing`, `rendering`) |
| `models/model-configurations/` | Optional provider & model capability manifests |
| `infrastructure/` | Docker Compose and deployment configs |
| `docs/` | Architecture, database, API, roadmap, and setup documentation |

---

## 4. Security & Privacy Architecture

- **Authentication:** Salted `scrypt` password hashing (Phase 1 built-in stdlib crypto—upgradable to Argon2id) + signed JWT access tokens (`HS256` with env-configured secret; `RS256`/EdDSA in production).
- **Secrets:** Never stored in frontend bundles, logs, or responses. API keys are encrypted at rest on the backend and stored in OS keyring (`keyring` crate) on desktop.
- **Role-Based Access Control (RBAC):** Enforced server-side on every endpoint (`user`, `pro`, `admin`).
- **Media Safety:** File extension & size validation on upload, no arbitrary shell commands from AI/user input, and no cookie scraping or unauthorized private APIs.
