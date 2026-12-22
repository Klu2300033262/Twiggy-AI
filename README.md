# Twiggy Genie

AI-powered food ordering platform built incrementally across stages:

1. **Twiggy Commerce API** (FastAPI + PostgreSQL + SQLAlchemy + Alembic)
2. **Authenticated Remote MCP Server** (Official Python MCP SDK)
3. **Genie AI Web Agent** (React + Vite + TypeScript + Tailwind + LangGraph + Gemini + SSE)

## Monorepo Structure

```text
twiggy-genie/
├── backend/       # FastAPI backend, SQLAlchemy, Alembic
├── frontend/      # React + Vite + TypeScript + Tailwind CSS
├── data/          # Official challenge dataset (raw) & validation scripts
├── docs/          # Analysis and design documentation
├── evals/         # Evaluation scripts (later stages)
├── tests/         # Automated tests
├── docker-compose.yml
├── .env.example
├── ARCHITECTURE.md
├── PROJECT_STATUS.md
└── AGENTS.md
```

## Quick Start (Windows PowerShell)

### 1. Environment Variables
```powershell
cd "c:\Twiggy AI\twiggy-genie"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

### 2. Python Virtual Environment & Backend Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### 3. Frontend Dependencies
```powershell
cd frontend
npm.cmd install
npm.cmd run build
cd ..
```

### 4. Start PostgreSQL (Docker Compose)
```powershell
docker compose up -d postgres
```

### 5. Run Backend & Frontend Locally
```powershell
# Terminal 1 — Backend
cd backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend
npm.cmd run dev
```

- Backend health: `http://localhost:8000/health`
- Backend Swagger docs: `http://localhost:8000/docs`
- Frontend status page: `http://localhost:5173`

### 6. Run Dataset Validation & Tests
```powershell
.\.venv\Scripts\python.exe data\scripts\validate_dataset.py
.\.venv\Scripts\python.exe -m pytest -v
```


## Live Production Deployment & Measured Evaluation

- **Frontend (Vercel)**: `https://twiggy-ai-six.vercel.app`
- **Backend API (Render)**: `https://twiggy-ai.onrender.com` (`GET /health`, `GET /docs`, `POST /mcp`)
- **Evaluated Baseline (`v0.10.0-evaluated`, `03ace3a`)**: `40/40` (100%), `0%` constraint violations, `0` unauthorized orders, `2.83` avg MCP calls, `17,821.5 ms` mean latency.
- **Final Release Evaluation (`release_results.{json,csv}`)**: `40/40` (100%), `0%` constraint violations, `0` unauthorized orders, `3.45` avg MCP calls, `16,184.8 ms` mean latency, `1,566,456` input / `6,237` output tokens on `gemini-3.5-flash-lite`, estimated standard API cost `$0.485531` (`$0.012138/intent`).
- **Deterministic Test Suite**: `46 passed, 1 warning` (`.\.venv\Scripts\python.exe -m pytest -v tests/`).
