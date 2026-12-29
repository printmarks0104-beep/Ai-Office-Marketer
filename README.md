# Local AI Marketing Agency (v1.0 – Hybrid Multi-Agent + 3D Virtual Office + CutFlow Edition)

A complete, local-first AI marketing department designed for everyday Windows 10/11 PCs (**AMD Ryzen 3, NVIDIA GTX 750 Ti, 16 GB RAM, SSD**) with **zero mandatory cloud subscriptions, zero mandatory Docker, and zero mandatory CUDA**.

## Key Features (All 17 Modules Live)
1. **Dashboard** — Live business summary, hardware/RAM telemetry, PHP 400 API budget gauge, and quick navigation.
2. **AI Marketing Team (3D Virtual Office)** — Free, lightweight Three.js walkable office (`WASD` to walk, `E` to inspect any of the 8 AI employees, color-coded live status beacons, **0 LLM tokens spent** on the 3D scene, plus a Low-Resource Pause 3D toggle).
3. **Campaign Manager** — Multi-agent 7-day campaign orchestrator across 8 specialized AI employees with sequential DAG execution, loop protection, and crash/restart recovery.
4. **Content Studio** — Draft creation, variation duplication, revision notes, and approval workflow.
5. **Graphic Designer** — Local Pillow + OpenCV promotional poster engine (4 templates, PNG/JPEG export, saved editable JSON projects).
6. **Video & Reels Editor (CutFlow AI Studio Bridge)** — Integrates your local `CutFlow-AI-Studio` workspace + `cutflow-ai-studio/v1` manifest export, plus a built-in sequential CPU-first FFmpeg H.264/AAC renderer (9:16 Reels, 1:1 Feed, 16:9 Landscape, `ffprobe` validation) and local `.srt` subtitle generator with burn-in.
7. **Caption Generator** — Natural Taglish, Filipino, and English copy grounded strictly in your saved Brand Profile with duplicate detection.
8. **Social Media Manager** & **9. Content Calendar** — `Asia/Manila` scheduling, duplicate-post `409` prevention, approval gating, and expired-post sweeps.
10. **Facebook Integration** — Official Facebook Graph API v21.0 Page authorization, OS Keyring / encrypted token vault, expiry warnings, Text/Photo/Video/3-Step Reel publishing, live status verification, duplicate publication blocking, and offline Manual Export Bundles.
11. **Media Library** — Unified local gallery for posters, clips, and rendered Reels with one-click reopen.
12. **Marketing Analytics** — Strictly real-data analytics (zero fabricated numbers; unavailable metrics labeled `N/A`), Facebook Graph insights sync, campaign comparison, and JSON export.
13. **AI Provider Manager** — Unified `AIRouter` for OpenAI, Anthropic Claude (disabled by default until explicitly enabled & budget-approved), and local Ollama (`qwen2.5:1.5b` CPU-first default), with a strict **PHP 400/month** budget guard (70% warn, 90% hard stop, 10% reserve).
14. **Automation Center** — Persistent `Asia/Manila` daily/weekly/monthly schedules with Approval Mode and RAM-pressure pausing.
15. **Brand Management** — Ground-truth business profile (colors, logo, products, prices, promotions, contacts) used by all agents.
16. **Resource Monitor** — Live CPU/RAM/Disk metrics, configurable Low Resource Mode limits (`1` LLM / `1` Video Render / `1` Transcription, `3072 MB` free RAM reserve), Pause Nonessential toggle, and **Emergency Stop All Heavy Tasks**.
17. **System Settings** — Online SQLite WAL backup & restore with path-traversal protection and Dark/Light theme toggle.

---

## Quick Start (Windows 10/11)

### Prerequisites
- **Python 3.10+** (checked on `PATH`)
- **FFmpeg & FFprobe** on `PATH` (e.g., `winget install Gyan.FFmpeg`)
- **Optional:** [Ollama](https://ollama.com/) (`ollama pull qwen2.5:1.5b`) for 100% offline AI generation
- **Optional:** Your local `CutFlow-AI-Studio` running on `http://127.0.0.1:3000` (or custom URL) for timeline editing inside Tab 6

### Launch
Double-click **`Start-Agency.bat`** (or run `.\Start-Agency.ps1` in PowerShell).  
The launcher automatically sets up `.venv`, installs dependencies, checks FFmpeg, starts the local backend at `http://127.0.0.1:8000`, and opens your browser.

---

## Troubleshooting
- **App runs slowly on 16 GB RAM:** Keep **Low Resource Mode: ON** in Tab 16 (`1` active LLM, `1` video render, `1` transcription, `3072 MB` free RAM reserve) and click **Pause 3D** in Tab 2 during heavy FFmpeg exports.
- **Ollama not detected:** Run `ollama serve` and `ollama pull qwen2.5:1.5b`, then click **Test Connection** in Tab 13.
- **Paid API request blocked:** Check your PHP 400 monthly budget gauge in Tab 13 (normal paid requests stop at 90% to reserve 10% for billing variance). Switch to Ollama (`PHP 0`) or confirm a budget increase.
- **Facebook token expired:** Re-authorize your Page Access Token in Tab 10, or click **Generate Manual Export Bundle** to post manually offline.
- **Database backup / recovery:** Create or restore timestamped SQLite snapshots anytime from Tab 17 (**System Settings**).

## Running Automated Tests
```bash
python3 scripts/check_dependencies.py
pytest -v
```
