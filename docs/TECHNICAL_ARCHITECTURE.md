# Local AI Marketing Agency — Technical Architecture (v1.0)

**Project:** Local AI Marketing Agency — Hybrid Multi-Agent Edition  
**Target Hardware:** AMD Ryzen 3, NVIDIA GTX 750 Ti, 16 GB RAM, SSD, Windows 10/11 (CPU-first, no mandatory CUDA/Docker/cloud)  
**Timezone Default:** `Asia/Manila`  
**Budget Default:** PHP 400/month (OpenAI PHP 300, Claude PHP 100 [disabled by default], Ollama PHP 0)

---

## 1. Architectural Principles

1. **Local-First & Offline-Capable:** Core storage (SQLite), media production (Pillow, OpenCV, FFmpeg, Faster-Whisper), scheduling, and local AI inference (Ollama) run on the user's machine with zero mandatory recurring software subscriptions.
2. **CPU-First, Sequential Heavy Workloads:** To remain stable on a Ryzen 3 / 16 GB RAM workstation, heavy workloads (LLM inference, FFmpeg video rendering, Faster-Whisper transcription) execute sequentially through a centralized Resource Manager that monitors available RAM (maintaining a >= 3 GB headroom target in Low Resource Mode).
3. **Single Unified Application:** One local FastAPI backend serving a REST API and a compiled React SPA frontend, backed by a single SQLite database in WAL mode.
4. **Centralized Provider-Independent AI Router:** All eight AI employees invoke a single `AIRouter` abstraction (`generate_text`, `generate_structured`, `review_content`, `classify_task`, `check_provider`, `estimate_cost`, `get_usage`, `switch_provider`). No agent implements direct provider SDK calls.
5. **Strict Financial & Publishing Guardrails:**
   - Pre-flight budget estimation rejects paid API calls before sending if they would breach the 90% ceiling (reserving 10% for billing variance) or daily/provider caps.
   - Never silently switch from offline/free to a paid provider.
   - Official APIs only (OpenAI API, Anthropic API, Meta Graph API). No browser scraping or fake publication states.
6. **Security & Local Privacy:** API keys stored via OS credential storage (Windows Credential Manager via `keyring`, with encrypted local fallback), never exposed to React, strict file upload validation and path-traversal guards, and local-only binding (`127.0.0.1`) with bearer token protection for sensitive endpoints.

---

## 2. System Architecture Diagram

```
+-------------------------------------------------------------------------+
|                    React 18 SPA Frontend (Vite)                         |
|  17 Navigation Modules | Dark/Light Theme | Live Resource Telemetry     |
+-----------------------------------+-------------------------------------+
                                    | HTTP / JSON (127.0.0.1:8000)
+-----------------------------------v-------------------------------------+
|                    FastAPI Application Server                           |
|  /api/v1/health  /api/v1/system  /api/v1/dashboard  /api/v1/providers   |
|  /api/v1/agents  /api/v1/campaigns  /api/v1/content  /api/v1/media      |
|  /api/v1/video   /api/v1/facebook   /api/v1/schedule /api/v1/analytics  |
+----+--------------------+--------------------+---------------------+----+
     |                    |                    |                     |
     v                    v                    v                     v
+------------+   +------------------+   +---------------+   +----------------+
|  Resource  |   | Central AI Router|   |  Multi-Agent  |   | Local Media &  |
|  Manager   |   |  & Budget Guard  |   |  Orchestrator |   | Social Engines |
| (psutil,   |   |  - OpenAI API    |   |  - 8 Agents   |   | - Pillow/CV2   |
|  locks,    |   |  - Claude API    |   |  - Task Queue |   | - FFmpeg       |
|  RAM guard)|   |  - Ollama Local  |   |  - Idempotency|   | - FasterWhisper|
+-----+------+   +--------+---------+   +-------+-------+   | - Meta Graph   |
      |                   |                     |           +--------+-------+
      +-------------------+---------------------+--------------------+
                                    |
                                    v
              +-------------------------------------------+
              |     SQLite Database (SQLAlchemy 2.x)      |
              |   17 Core Tables + WAL + Backup/Restore   |
              +-------------------------------------------+
```

---

## 3. Technology Stack

| Layer | Technology | Rationale |
|---|---|---|
| Backend API | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 | Fast async/sync I/O, strict schema validation, low memory footprint. |
| Database | SQLite (WAL mode) + SQLAlchemy 2.x | Zero-config, single-file local database, easy atomic backup/restore. |
| Hardware & Resource Monitoring | `psutil`, `platform`, `shutil`, `subprocess` (nvidia-smi / wmic / ffmpeg) | Accurate RAM, CPU, disk, GPU/VRAM, and external binary detection without CUDA. |
| Frontend | React 18, Vite, CSS Custom Properties | Clean responsive SPA with dark/light themes, builds to static files served by FastAPI. |
| Graphics Engine (Phase 4) | Pillow, OpenCV, SVG/Cairo or Pillow vector templates | Fast CPU-based poster generation with editable JSON project configs. |
| Video & Subtitles (Phase 6) | FFmpeg, PySceneDetect, Faster-Whisper (tiny/base INT8 CPU) | Reliable local 720p/1080p H.264 rendering and Taglish/English SRT transcription. |
| Scheduling (Phase 8) | Persistent SQLite-backed APScheduler (`Asia/Manila`) | Survives restarts and recovers missed jobs without publishing expired posts. |
| Credentials & Security | `keyring` (Windows Credential Manager) | Keeps API keys and Meta tokens out of plaintext configs and frontend bundles. |

---

## 4. Database Schema (17 Core Tables)

All 17 required tables are defined in `backend/models/tables.py` in Phase 1:

1. `businesses` — Multi-business profile support (name, industry, contact, address, target customers, preferred languages).
2. `brand_settings` — Colors, typography, logo path, voice, marketing guidelines, services/products JSON catalog.
3. `campaigns` — Campaign goals, date ranges, status, shared context JSON, approval policy.
4. `agents` — The 8 AI employees (role, system instructions, assigned provider/model, status, budget allocation).
5. `agent_tasks` — Unique task UUID, idempotency key, parent/dependency links, status, retry count, input/output JSON.
6. `generated_content` — Captions, headlines, hashtags, language, variations, QA status, campaign linkage.
7. `media_assets` — Local file paths (validated inside media root), type, dimensions, editable poster project JSON.
8. `video_projects` — Source clips, trim/merge timeline JSON, subtitle SRT path, aspect ratio, render preset, output validation status.
9. `social_accounts` — Authorized Facebook Pages, encrypted token reference, permissions, token expiry timestamp.
10. `scheduled_posts` — Target platform/page, content/media refs, scheduled UTC & Manila times, approval state, idempotency key.
11. `publication_records` — Verified Meta Graph API response IDs, permalink, publish timestamp, error/retry logs.
12. `api_providers` — OpenAI, Claude (disabled by default), Ollama (default offline), model pricing config JSON, health status.
13. `usage_records` — Provider, model, agent, input/output tokens, estimated USD/PHP cost, reconciliation status.
14. `budget_settings` — Monthly ceiling (default PHP 400), daily ceiling, provider allocations, warn/stop/reserve thresholds (70%/90%/10%), FX rate.
15. `automation_schedules` — Daily/weekly/monthly recurring workflow definitions in `Asia/Manila`.
16. `analytics` — Real platform metrics (reach, impressions, reactions, comments, shares, clicks, video views) with explicit availability flags.
17. `application_logs` — Structured audit trail for tasks, provider switches, budget blocks, and errors.

---

## 5. Low Resource Mode Policy

Automatically recommended when total RAM <= 16 GB or no dedicated high-VRAM GPU is detected:
- `max_active_llm_requests = 1`
- `max_active_video_renders = 1`
- `max_active_transcriptions = 1`
- `llm_context_limit = 4096`
- `min_free_ram_mb = 3072` (3 GB reserve)
- `pause_nonessential_on_memory_pressure = True`
- `default_video_preview_resolution = "720p"`

All limits are persisted and user-configurable via the API and UI.
