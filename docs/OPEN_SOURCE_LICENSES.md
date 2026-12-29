# Open-Source License Inventory

All dependencies used by **Local AI Marketing Agency (v1.0)** are free, open-source, and require no commercial runtime licenses.

## Python Backend Dependencies
| Package | Purpose | License |
|---|---|---|
| FastAPI | Local REST API server | MIT |
| Uvicorn | ASGI HTTP server | BSD-3-Clause |
| SQLAlchemy 2.x | SQLite ORM & WAL database layer | MIT |
| Pydantic 2.x | Request/response & config validation | MIT |
| Pillow (PIL) | Local promotional poster rendering | HPND / MIT-CMU |
| OpenCV (`opencv-python-headless`) | Image processing & graphic effects | Apache-2.0 |
| httpx | Official OpenAI, Claude, Ollama & Facebook Graph HTTP client | BSD-3-Clause |
| psutil | Hardware CPU/RAM/disk detection | BSD-3-Clause |
| cryptography | Fernet local encrypted credential vault | Apache-2.0 / BSD |
| keyring (optional) | Windows Credential Manager integration | MIT |
| faster-whisper (optional) | Local CPU speech-to-text subtitles | MIT |
| pytest | Automated QA test suite | MIT |

## Frontend Dependencies
| Package | Purpose | License |
|---|---|---|
| React & ReactDOM 18 | Web UI framework | MIT |
| Three.js | Free built-in low-poly 3D Virtual AI Office | MIT |
| Vite & `@vitejs/plugin-react` | Frontend bundler | MIT |

## External Local Media & AI Tools
| Tool | Purpose | License |
|---|---|---|
| FFmpeg / FFprobe | Local CPU-first video & Reels encoding (invoked as separate CLI subprocess) | LGPL-2.1+ / GPL-2.0+ (depending on user build) |
| Ollama (optional) | Local offline LLM runner (`qwen2.5:1.5b`) | MIT |
| CutFlow AI Studio (optional) | User's local timeline video editor bridge | User-owned repository |
