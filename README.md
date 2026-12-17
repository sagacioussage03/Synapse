# 🧠 Project Synapse

**Synapse** is the central controller of a headless, self-hosted home server running on an Android phone (Termux). One dashboard, reachable from any browser on your LAN, lets you:

- start and stop the other apps and services on the phone (PostgreSQL, Ollama, Dendrite-LLM),
- manage scheduled cron jobs,
- monitor system health (CPU, memory, battery, network, processes),
- trigger phone hardware (torch, text-to-speech, vibration),
- view a live camera feed.

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Your Browser                         │
│              (any device on the LAN)                    │
└────────────────────────┬────────────────────────────────┘
                         │  HTTP
         ┌───────────────┴───────────────┐
         ▼                               ▼
┌─────────────────┐            ┌──────────────────┐
│  React Frontend │            │  FastAPI Backend  │
│  (Vite :5173)   │───────────▶│  (Uvicorn :8000)  │
└─────────────────┘   REST     └────────┬─────────┘
                                        │
        ┌───────────────┬───────────────┼────────────────┐
        ▼               ▼               ▼                ▼
  ┌───────────┐  ┌─────────────┐  ┌───────────┐  ┌──────────────┐
  │ Termux-API│  │  crontab    │  │ Service   │  │ psutil /     │
  │ torch,tts,│  │  (crond)    │  │ handlers  │  │ /proc        │
  │ vibrate   │  │             │  │           │  │              │
  └───────────┘  └─────────────┘  └─────┬─────┘  └──────────────┘
                                        │
                      ┌─────────────────┼──────────────────┐
                      ▼                 ▼                  ▼
                 PostgreSQL           Ollama          Dendrite-LLM
                   :5432              :11434        :8001 / :3000
```

| Layer        | Tech                                              |
|--------------|---------------------------------------------------|
| **Frontend** | React 19, Vite 7, React Router 7, Axios           |
| **Backend**  | Python, FastAPI, Uvicorn, psutil, PyYAML          |
| **Hardware** | Termux-API (`termux-torch`, `termux-tts-speak`, `termux-vibrate`, `termux-battery-status`) |
| **Services** | Managed via `pg_ctl`, `pkill`/`ollama serve`, and each app's own `start.sh`/`stop.sh` |
| **Cron**     | The live user crontab (`crond` from `cronie`) plus a `jobs.json` metadata file |

---

## 📋 Prerequisites

| Requirement        | Notes                                                              |
|--------------------|--------------------------------------------------------------------|
| **Android phone**  | Running [Termux](https://termux.dev)                               |
| **Python 3.10+**   | `pkg install python`                                               |
| **Node.js 18+**    | `pkg install nodejs`                                               |
| **termux-api**     | `pkg install termux-api` **and** the Termux:API app from F-Droid   |
| **cronie**         | `pkg install cronie` (for the Cron tab)                            |
| **Sibling projects** | Cloned under `~/projects/`: `Dendrite-LLM`, `Dendrite-cron-jobs` (see [Expected layout](#-expected-layout-on-the-phone)) |
| **IP Webcam** *(optional)* | Android app serving video on port `8081` for the Live Feed page |

---

## 📂 Expected Layout on the Phone

Synapse uses hardcoded paths under `~/projects/`. Keep this layout, or edit the constants listed below.

```
~/projects/
├── Synapse/               ← this repo
├── Dendrite-LLM/          ← managed service (start.sh / stop.sh)
├── Dendrite-cron-jobs/    ← cron scripts (read by the Cron tab)
└── ollama-logs/ollama.log ← written by Synapse when it starts Ollama
```

| Constant                | Defined in                                          | Value |
|-------------------------|-----------------------------------------------------|-------|
| `CRON_JOBS_DIR`         | `backend/routers/cronjobs/__init__.py`              | `~/projects/Dendrite-cron-jobs` |
| `DENDRITE_DIR`          | `backend/routers/services/dendrite_llm.py`          | `~/projects/Dendrite-LLM` |
| `OLLAMA_LOG`            | `backend/routers/services/ollama.py`                | `~/projects/ollama-logs/ollama.log` |
| `PG_DATA`               | `backend/routers/services/postgresql.py`            | `$PREFIX/var/lib/postgresql` |

---

## 🚀 Setup

```bash
cd ~/projects
git clone <your-synapse-repo-url> Synapse
cd Synapse

# Python venv lives INSIDE the project (git-ignored)
python -m venv venv-Synapse
source venv-Synapse/bin/activate
pip install -r backend/requirements.txt

# Frontend
cd frontend && npm install && cd ..
```

---

## ▶️ Running Synapse

### Background mode (recommended on the phone)

```bash
chmod +x start_bg.sh stop.sh    # first time only
./start_bg.sh
```

`start_bg.sh` will:
- activate `venv-Synapse` if it exists,
- start the **FastAPI backend** on `:8000` (log: `backend/backend.log`),
- start the **Vite dev server** on `:5173` (log: `frontend/frontend.log`),
- write both PIDs to `synapse.pid` and refuse to start if that file already exists.

Stop everything with:

```bash
./stop.sh
```

`stop.sh` kills the saved PIDs, then falls back to `pkill -f "uvicorn main:app"` and `pkill -f vite` for lingering children.

> If Synapse was killed uncleanly, `synapse.pid` may be stale. `./stop.sh` clears it.

### Manual mode

```bash
# Terminal 1 — backend
source venv-Synapse/bin/activate
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000

# Terminal 2 — frontend
cd frontend
npm run dev -- --host 0.0.0.0
```

### Accessing the dashboard

```
http://<phone-ip>:5173
```

Find the phone's IP with `ifconfig` or `termux-wifi-connectioninfo`.

---

## 🔧 Configuration

### Frontend → backend URL

`frontend/src/services/api.js` picks the backend address in this order:

1. `VITE_API_BASE` from `frontend/.env` / `.env.local`, if set.
2. Otherwise `http://<hostname you typed in the browser>:8000`.

This needs no maintenance and survives IP changes. **Leave `VITE_API_BASE` unset** (there is no `.env` file by default). The Live Feed page works the same way: it uses `http://<same host>:8081/video`, overridable with `VITE_CAMERA_URL`. `.env` files are git-ignored.

### `config.yaml`

Holds `synapse.host`, `backend_port` and `frontend_port`, plus a `services:` list for external companion apps (currently empty, exposed at `GET /config/services`). The managed services (PostgreSQL, Ollama, Dendrite-LLM) are **not** read from this file. They are registered in code, see below.

---

## 🔌 Backend API

All routes are served by `backend/main.py` (CORS open, every request logged with its duration).

| Method | Path | Purpose |
|--------|------|---------|
| GET  | `/` | Health ping |
| GET  | `/config/services` | Companion apps from `config.yaml` |
| **Hardware** | | |
| POST | `/hardware/torch/{on\|off}` | Flashlight |
| POST | `/hardware/speak?text=…` | Text-to-speech (kills overlapping TTS, 30 s timeout) |
| POST | `/hardware/vibrate?duration_ms=500` | Vibrate |
| **System** | | |
| GET  | `/system/health` | CPU, memory, uptime, etc. |
| GET  | `/system/processes` | Process list |
| GET  | `/system/network` | Network status / traffic |
| GET  | `/system/battery` | `termux-battery-status` JSON |
| **Services** | | |
| GET  | `/services/status` | Status of every registered service, incl. dependency state |
| POST | `/services/{id}/start` | Start (refused with 400 if dependencies are down) |
| POST | `/services/{id}/stop` | Stop |
| **Cron jobs** | | |
| GET  | `/api/cron-jobs` | Jobs from `jobs.json` merged with live crontab state |
| POST | `/api/cron-jobs/{id}/toggle` | Enable/disable (comments/uncomments the crontab line) |
| GET/POST | `/api/cron-jobs/daemon` | Check / start / stop `crond` |
| GET  | `/api/cron-jobs/crontab-raw` | Raw `crontab -l` |

### Managed services

Defined in `backend/routers/services/`. Each is a `BaseService` subclass (`get_status`, `start`, `stop`) registered in `__init__.py`.

| ID | Port(s) | Depends on | Start / stop mechanism |
|----|---------|------------|------------------------|
| `postgresql` | 5432 | none | `pg_ctl -D $PREFIX/var/lib/postgresql start/stop` |
| `ollama` | 11434 | none | `OLLAMA_HOST=0.0.0.0 ollama serve` / `pkill ollama` |
| `dendrite-llm` | 8001, 3000 | `postgresql`, `ollama` | `~/projects/Dendrite-LLM/start.sh` / `stop.sh` |

Status is derived from process checks, PID files and TCP port probes.

### Cron jobs

The **live crontab is the source of truth** for on/off. `backend/routers/cronjobs/jobs.json` only provides display metadata. Scripts live in the separate [Dendrite-cron-jobs](../Dendrite-cron-jobs) repo.

Current jobs: **Stand-Up Reminder** (hourly 8–22), **News Reader** (08:05 daily), **Battery Checker** (every 15 min).

### Logging

`backend/logger.py` writes to `backend/synapse.log`. The file is wiped on every start and truncated at 10 MB. Output also goes to the console.

---

## 🖥 Frontend Pages

| Route | Page | Source |
|-------|------|--------|
| `/` | Dashboard (hardware controls, quick status) | `features/dashboard/` |
| `/camera` | Live Feed (IP Webcam stream on `:8081/video`) | `features/camera/` |
| `/health` | System health | `features/health/` |
| `/services` | Services start/stop panel | `features/bots/BotsPage.jsx` |
| `/cron` | Cron jobs & daemon control | `features/cronjobs/` |

---

## 📁 Project Structure

```
Synapse/
├── backend/
│   ├── main.py                    # FastAPI entry, CORS, request logging
│   ├── config.py                  # config.yaml loader
│   ├── logger.py                  # centralised logging (synapse.log)
│   ├── requirements.txt
│   └── routers/
│       ├── hardware.py            # torch, speak, vibrate
│       ├── system.py              # health, processes, network, battery
│       ├── cronjobs/
│       │   ├── __init__.py        # cron endpoints
│       │   └── jobs.json          # job display metadata
│       └── services/
│           ├── __init__.py        # BaseService, registry, /services routes
│           ├── postgresql.py
│           ├── ollama.py
│           └── dendrite_llm.py
├── frontend/
│   └── src/
│       ├── App.jsx                # routes
│       ├── components/            # NavBar, Button, PageSection
│       ├── features/              # dashboard, camera, health, bots, cronjobs
│       └── services/api.js        # Axios clients
├── config.yaml
├── start_bg.sh                    # background launcher (writes synapse.pid)
├── stop.sh
└── README.md
```

---

## ➕ Adding a New Managed Service

1. Create `backend/routers/services/my_app.py` with a `BaseService` subclass (`id`, `name`, `icon`, `description`, `ports`, `dependencies`, `dependents`, plus `get_status`/`start`/`stop`).
2. Import and `register(MyAppService())` in `backend/routers/services/__init__.py`.
3. It appears automatically on the **Services** page.

## ➕ Adding a New Cron Job

1. Add the script to the **Dendrite-cron-jobs** repo and deploy it to the phone.
2. Add its crontab line (`crontab -e`).
3. Add an entry to `backend/routers/cronjobs/jobs.json` (`id`, `name`, `description`, `script` relative to the cron-jobs dir, `cron_expression`, `enabled`, `created_at`).

## ➕ Adding a New Page

Add a router in `backend/routers/`, include it in `main.py`, then add a folder under `frontend/src/features/`, a `<Route>` in `App.jsx` and a link in `NavBar.jsx`.

---

## ⚠️ Security Note

The API has **no authentication**, allows CORS from any origin, and listens on `0.0.0.0`. It can run hardware commands, edit the crontab and start/stop services. Run it on a trusted LAN only. Add auth before exposing it beyond that.

---

## 📝 License

Personal use. Add a license file if you plan to open-source it.
