# AgentFlow — Multi-Agent AI Workflow Automation Platform

[![CI](https://github.com/singhsharman2907-afk/AgentFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/singhsharman2907-afk/AgentFlow/actions/workflows/ci.yml)

**AgentFlow** is a production-grade multi-agent AI workflow automation SaaS platform. Users can design, configure, execute, and monitor collaborative teams of specialized AI agents (**Planner**, **Research**, **Analysis**, **Writer**, and **Reviewer**) powered by **LangGraph** state graphs, real LLM provider adapters (**Google Gemini** & **OpenAI**), sandboxed tool calling, human-in-the-loop approval checkpoints, and real-time **React Flow** WebSocket telemetry.

---

## Key Features

- **Autonomous Multi-Agent Collaboration**:
  - **Planner Agent**: Decomposes complex prompts into ordered subtasks, search queries, and success criteria.
  - **Research Agent**: Executes live web searches, SSRF-safe web fetches, and stores findings in semantic memory.
  - **Analysis Agent**: Evaluates comparative metrics, business models, and risks using safe AST math evaluation.
  - **Writer Agent**: Synthesizes structured executive Markdown reports with comparison tables and citations.
  - **Reviewer Agent**: Audits output quality against success criteria and routes conditional revision loops (`needs_revision` → `writer` → `reviewer`) until approved.
- **Visual LangGraph Workflow Builder**: Interactive **React Flow** canvas to inspect, add, connect, and configure agent nodes, conditional edges, retry limits, and human approval checkpoints.
- **Human-in-the-Loop (HITL) Approval Checkpoints**: Pause workflow execution mid-graph, inspect intermediate drafts and insights, and approve, request revisions, or reject execution.
- **Resilient Execution & Failure Recovery**: Per-node exponential backoff retries and persistent SQL state snapshots allowing failed runs to resume from the exact failed node without re-running completed agents.
- **Real-Time Telemetry**: Authenticated WebSocket streams update graph node states, inter-agent handoff messages, and tool calls live.
- **Security & Multi-Tenancy**: Bcrypt password hashing, revocable JWT authentication, strict per-user resource ownership, Fernet-encrypted API key storage, sliding-window rate limiting, and SSRF-protected web tools.
- **Modern SaaS Interface**: Dark/light themes, responsive sidebar navigation, Markdown report preview & `.md` export, usage analytics, and provider settings.

---

## Application Screenshots

> Captured from the live running AgentFlow application (`frontend/` + `backend/`):

| Overview & Autonomous Launcher | Visual Workflow Builder (React Flow) |
| :---: | :---: |
| ![Overview Dashboard](docs/screenshots/overview.png) | ![Workflow Builder](docs/screenshots/workflow-builder.png) |

| Specialized Agents Console | Usage & Telemetry Analytics |
| :---: | :---: |
| ![Agents Console](docs/screenshots/agents.png) | ![Usage & Telemetry](docs/screenshots/usage.png) |

---

## System Architecture

```mermaid
flowchart TB
    UI["React + Vite + React Flow UI"]
    WS["Authenticated WebSocket Hub"]
    API["FastAPI REST API + JWT + Rate Limiter"]
    SVC["Service Layer (Workflow, Execution, Auth, Settings)"]
    LG["LangGraph StateGraph Orchestrator"]
    TOOLS["Sandboxed Tools (Web Search, Fetch, AST Math, Memory)"]
    LLM["LLM Provider Adapters (Gemini / OpenAI)"]
    DB[("PostgreSQL / SQLite State & Checkpoints")]

    UI <-->|REST / JSON| API
    UI <-->|Live Node & Message Events| WS
    API --> SVC
    SVC --> DB
    SVC --> LG
    LG --> LLM
    LG --> TOOLS
    LG -->|Events| WS
    LG -->|Snapshots & Steps| DB
```

### Multi-Agent Execution & Conditional Revision Loop

```mermaid
stateDiagram-v2
    [*] --> Planner
    Planner --> Research: Subtasks & Search Plan
    Research --> Analysis: Verified Findings & Citations
    Analysis --> Writer: Comparisons & Insights
    Writer --> ApprovalGate: Draft Report
    ApprovalGate --> Reviewer: Approved / Auto-Pass
    ApprovalGate --> Writer: Human Requested Edits
    Reviewer --> [*]: Verdict = approved
    Reviewer --> Writer: Verdict = needs_revision
```

For full architectural specifications and ER diagrams, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), Zustand, React Markdown |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (Async), WebSockets, Uvicorn |
| **Agentic AI** | LangGraph, LangChain Core, `langchain-google-genai` (Gemini), `langchain-openai` (OpenAI / Compatible) |
| **Database** | PostgreSQL (`pgvector/pgvector:pg16` in Docker) + SQLite (`aiosqlite` for local dev & CI) |
| **Security** | Bcrypt, PyJWT (with `jti` revocation), Cryptography Fernet, Sliding-Window Rate Limiter |
| **DevOps & QA** | Docker, Docker Compose, Nginx, GitHub Actions CI, Pytest, Ruff, Vitest |

---

## Project Structure

```text
AgentFlow/
├── backend/
│   ├── app/
│   │   ├── agents/          # LangGraph orchestrator, LLM adapters, tools, memory, defaults
│   │   ├── api/             # Modular FastAPI REST & WebSocket routers
│   │   ├── core/            # Config, async DB, JWT/Fernet security, rate limiting, exceptions
│   │   ├── models/          # SQLAlchemy ORM models
│   │   ├── schemas/         # Pydantic v2 request/response contracts
│   │   ├── services/        # Auth, agent, workflow, execution, settings, WS services
│   │   └── main.py          # FastAPI app factory & lifespan
│   ├── tests/               # Pytest unit & integration suite
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/             # Typed API & WebSocket client
│   │   ├── components/      # AppShell, WorkflowCanvas (React Flow), StatusBadge, MetricCard
│   │   ├── pages/           # Overview, WorkflowBuilder, Agents, Executions, ExecutionDetail, Usage, Settings
│   │   ├── store/           # Zustand auth & theme stores
│   │   └── __tests__/       # Vitest component tests
│   └── package.json
├── docker/                  # Backend & Frontend Dockerfiles + Nginx config
├── docs/                    # Architecture documentation & screenshots
├── .github/workflows/ci.yml # Automated CI pipeline
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Local Setup Instructions

### Prerequisites
- Python 3.12+
- Node.js 20+ and npm
- A Google Gemini API key or OpenAI API key (configured via `.env` or in the UI **Settings** page)

### 1. Clone & Configure Environment

```bash
git clone https://github.com/singhsharman2907-afk/AgentFlow.git
cd AgentFlow
cp .env.example .env
```

Edit `.env` and set a strong `SECRET_KEY` and your `GEMINI_API_KEY` and/or `OPENAI_API_KEY` (or leave keys blank and configure them encrypted per-user inside **Settings** after registering).

### 2. Start the Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Backend interactive OpenAPI docs are available at `http://localhost:8000/docs`.

### 3. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, register an account (which automatically provisions the 5 core specialized agents and 2 starter workflows), and launch a task!

---

## Environment Configuration

| Variable | Description | Default |
| :--- | :--- | :--- |
| `SECRET_KEY` | Signing key for JWTs and Fernet API key encryption | Dev placeholder (change in prod) |
| `DATABASE_URL` | Async SQLAlchemy URL (`sqlite+aiosqlite` or `postgresql+psycopg`) | `sqlite+aiosqlite:///./data/agentflow.db` |
| `DEFAULT_LLM_PROVIDER` | Default LLM provider (`gemini` or `openai`) | `gemini` |
| `DEFAULT_LLM_MODEL` | Default model identifier | `gemini-2.5-flash` |
| `GEMINI_API_KEY` | Server-level Google Gemini API key (optional if set in UI) | `""` |
| `OPENAI_API_KEY` | Server-level OpenAI API key (optional if set in UI) | `""` |
| `OPENAI_BASE_URL` | Optional OpenAI-compatible base URL | `""` |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | API execution rate limit per IP | `120` |

---

## API Overview

| Method & Endpoint | Purpose |
| :--- | :--- |
| `POST /api/auth/register` | Register user & seed 5 default agents + starter workflows |
| `POST /api/auth/login` | Authenticate & obtain JWT bearer token |
| `POST /api/auth/logout` | Revoke active JWT token |
| `GET /api/agents`, `POST /api/agents`, `PATCH /api/agents/{id}` | Manage specialized & custom agents |
| `GET /api/workflows`, `POST /api/workflows`, `PATCH /api/workflows/{id}` | Manage visual workflow DAGs & configs |
| `POST /api/workflows/{id}/execute` | Execute a workflow asynchronously |
| `POST /api/executions/quick-run` | Run a prompt immediately using the default multi-agent pipeline |
| `GET /api/executions/{id}` | Inspect execution state, steps, tool calls, checkpoints, and report |
| `POST /api/executions/{id}/approve` | Approve, request revision, or reject at a human approval checkpoint |
| `POST /api/executions/{id}/retry` | Resume failed execution from last saved checkpoint |
| `GET /api/executions/{id}/export` | Download final report as `.md` |
| `PUT /api/settings/providers` | Encrypt and persist provider API keys & default model |
| `GET /api/usage/summary` | Token consumption, estimated cost, and agent telemetry |
| `WS /api/ws/executions/{id}?token=<jwt>` | Real-time node status and agent message stream |

---

## Testing

### Backend Tests (Pytest)

```bash
cd backend
pytest -v --cov=app --cov-report=term-missing
```

### Frontend Tests & Build (Vitest + TypeScript + Vite)

```bash
cd frontend
npm test
npm run build
```

---

## Docker Deployment

Run the full PostgreSQL (`pgvector`), FastAPI backend, and Nginx-served React frontend stack:

```bash
docker compose up --build -d
```

- Frontend UI: `http://localhost:3000`
- Backend API: `http://localhost:8000`

---

## Future Improvements
- Streaming token-by-token output over WebSockets during long Writer drafts.
- Parallel fan-out branch execution for multi-topic Research sub-agents.
- PostgreSQL `pgvector` HNSW index integration for large-scale semantic knowledge bases.
- Role-based team workspaces and shareable workflow marketplace templates.
