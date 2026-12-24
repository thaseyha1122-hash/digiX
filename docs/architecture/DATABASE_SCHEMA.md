# DigiX AI Studio — Database Schema

**Engine:** PostgreSQL (production) / SQLite (local development & desktop offline cache)  
**ORM:** SQLAlchemy 2.x (async-ready declarative models)

---

## 1. Phase 1 Core Entities (Implemented)

### `users`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | `UUID / String(36)` | Primary key |
| `email` | `String(255)` | Unique, indexed |
| `full_name` | `String(120)` | Display name |
| `password_hash` | `String(255)` | Salted `scrypt` hash |
| `role` | `String(32)` | `user` \| `admin` |
| `plan_code` | `String(32)` | `free` \| `pro` \| `business` |
| `is_active` | `Boolean` | Default `true` |
| `created_at` | `DateTime(tz)` | UTC timestamp |

### `projects`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | `UUID / String(36)` | Primary key |
| `owner_id` | `String(36)` | FK → `users.id` |
| `title` | `String(200)` | Project name |
| `description` | `Text` | Optional description |
| `project_type` | `String(40)` | `translation` \| `generation` \| `voiceover` \| `subtitles` \| `editor` |
| `source_language` | `String(16)` | e.g., `en`, `zh`, `auto` |
| `target_language` | `String(16)` | e.g., `km`, `en` |
| `status` | `String(32)` | `draft` \| `processing` \| `completed` \| `failed` |
| `thumbnail_url` | `String(512)` | Nullable |
| `created_at` | `DateTime(tz)` | UTC timestamp |
| `updated_at` | `DateTime(tz)` | UTC timestamp |

### `processing_jobs`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | `UUID / String(36)` | Primary key |
| `owner_id` | `String(36)` | FK → `users.id` |
| `project_id` | `String(36)` | Nullable FK → `projects.id` |
| `job_type` | `String(40)` | `transcribe` \| `translate` \| `tts` \| `render` \| `separate` \| `generate` |
| `status` | `String(32)` | `PENDING` \| `RUNNING` \| `WAITING_FOR_APPROVAL` \| `COMPLETED` \| `FAILED` \| `CANCELLED` |
| `progress` | `Integer` | `0`–`100` |
| `output_path` | `String(512)` | Nullable |
| `error_message` | `Text` | Nullable |
| `ai_minutes_used` | `Float` | Metered usage |
| `created_at` | `DateTime(tz)` | UTC timestamp |
| `updated_at` | `DateTime(tz)` | UTC timestamp |

### `ai_providers`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | `UUID / String(36)` | Primary key |
| `owner_id` | `String(36)` | FK → `users.id` |
| `provider_key` | `String(40)` | `openai` \| `gemini` \| `groq` \| `openrouter` \| `ollama` \| `comfyui` |
| `display_name` | `String(100)` | User-facing name |
| `default_model` | `String(120)` | Nullable |
| `base_url` | `String(512)` | Nullable (e.g., Ollama local URL) |
| `is_enabled` | `Boolean` | Default `false` |
| `has_api_key` | `Boolean` | Never exposes raw secret in API responses |
| `encrypted_secret` | `Text` | Encrypted at rest (never returned) |
| `capabilities` | `JSON` | e.g., `["llm", "translation"]` |
| `updated_at` | `DateTime(tz)` | UTC timestamp |

### `media_assets`
| Column | Type | Notes |
| --- | --- | --- |
| `id` | `UUID / String(36)` | Primary key |
| `owner_id` | `String(36)` | FK → `users.id` |
| `project_id` | `String(36)` | Nullable FK → `projects.id` |
| `name` | `String(255)` | Asset filename |
| `category` | `String(40)` | `video` \| `image` \| `audio` \| `voiceover` \| `subtitle` \| `generated` \| `export` |
| `mime_type` | `String(120)` | MIME type |
| `size_bytes` | `BigInteger` | File size |
| `storage_key` | `String(512)` | Object storage key or local reference |
| `duration_secs` | `Float` | Nullable |
| `created_at` | `DateTime(tz)` | UTC timestamp |

---

## 2. Planned Entities (Phases 2–10)

- **Identity & Billing:** `roles`, `permissions`, `plans`, `subscriptions`, `audit_logs`, `notifications`
- **Translation & Media:** `videos`, `audio_assets`, `subtitles`, `translation_segments`, `glossary_terms`
- **Voice & Consent:** `voice_profiles`, `voice_consents` (explicit owner permission & deletion audit trail)
- **AI & Usage:** `ai_models`, `ai_usage`
- **Rendering:** `render_jobs`
- **Agents & Automation:** `agents`, `agent_runs`, `workflows`, `workflow_nodes`, `workflow_executions`, `integrations`
