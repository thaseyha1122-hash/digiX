# DigiX AI Studio — API Design

**Base URL (dev):** `http://127.0.0.1:8000/api/v1`  
**Interactive Docs (Swagger):** `http://127.0.0.1:8000/docs`  
**Auth Scheme:** `Authorization: Bearer <jwt_token>`

---

## 1. Phase 1 Endpoints (Implemented)

### Health & System
| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Service status, version, environment, database dialect |

### Authentication
| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Public | Create user account (default `free` plan) and return JWT |
| `POST` | `/api/v1/auth/login` | Public | Verify email/password and return JWT |
| `GET` | `/api/v1/auth/me` | Bearer | Return authenticated user profile & plan |

### Dashboard
| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/dashboard/summary` | Bearer | Aggregated KPIs (projects, renders, jobs, AI minutes, storage), recent projects, and recent jobs |

### Projects
| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/projects` | Bearer | List user projects (newest first) |
| `POST` | `/api/v1/projects` | Bearer | Create a new project |
| `GET` | `/api/v1/projects/{project_id}` | Bearer | Fetch project details |
| `PATCH` | `/api/v1/projects/{project_id}` | Bearer | Update project title, description, languages, or status |
| `DELETE` | `/api/v1/projects/{project_id}` | Bearer | Delete a project owned by the user |

### Processing Jobs / Render Queue
| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/jobs` | Bearer | List jobs with optional `?status=` filter |
| `POST` | `/api/v1/jobs/{job_id}/cancel` | Bearer | Cancel a `PENDING`/`RUNNING` job |
| `POST` | `/api/v1/jobs/{job_id}/retry` | Bearer | Re-queue a `FAILED`/`CANCELLED` job |

### AI Providers (Settings & Models)
| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/providers` | Bearer | List configured AI providers (never exposes API keys) |
| `PUT` | `/api/v1/providers/{provider_key}` | Bearer | Update model, base URL, enabled flag, or API key |

---

## 2. Planned Endpoints (Phases 2–10)
- `POST /api/v1/media/upload`, `GET /api/v1/media`, `DELETE /api/v1/media/{id}`
- `POST /api/v1/translate/pipeline`, `GET/PATCH /api/v1/projects/{id}/segments`
- `POST /api/v1/voice/synthesize`, `POST /api/v1/voice/profiles` (with consent record)
- `POST /api/v1/subtitles/import`, `GET /api/v1/subtitles/{id}/export`
- `POST /api/v1/generate/text-to-video`, `POST /api/v1/generate/image-to-video`
- `GET/POST /api/v1/agents`, `POST /api/v1/agents/{id}/run`, `POST /api/v1/agent-runs/{id}/approve`
- `GET/POST /api/v1/workflows`, `POST /api/v1/workflows/{id}/execute`
- `WS /api/v1/ws/jobs` — Live job progress and agent state updates
