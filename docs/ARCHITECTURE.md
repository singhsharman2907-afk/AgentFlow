# AgentFlow — System Architecture & Engineering Specification

## 1. Requirements Analysis

### 1.1 Functional Requirements
- **Authentication & Multi-Tenancy**: User registration, login/logout, bcrypt/Argon2 password hashing, JWT access tokens, protected API routes and WebSocket channels, strict per-user ownership of agents, workflows, executions, and API provider configurations.
- **Specialized Multi-Agent Registry**: Five core specialized agents (`Planner`, `Research`, `Analysis`, `Writer`, `Reviewer`) with customizable system instructions, roles, allowed tools, JSON input/output schemas, execution status, and support for user-created custom agents.
- **Autonomous Multi-Agent Orchestration (LangGraph)**:
  - Task decomposition into structured subtasks (`Planner`).
  - Sequential and conditional graph routing (`Reviewer` -> `approved` or `needs_revision` loop back to `Writer` / `Research`).
  - Shared typed workflow state (`WorkflowState`) and structured agent-to-agent handoff messages.
  - Real LLM provider adapters (Google Gemini & OpenAI / OpenAI-compatible) with tool calling and Pydantic structured outputs.
  - Automatic retry with exponential backoff for transient LLM/tool failures and manual failure recovery from the last completed checkpoint.
  - Human-in-the-loop (HITL) approval checkpoints that pause graph execution before sensitive actions or final report release.
- **SaaS Workflow Dashboard (React + React Flow)**:
  - Overview dashboard with execution KPIs and quick-start task launcher.
  - Visual Workflow Builder & Editor powered by React Flow (`@xyflow/react`) for designing agent nodes, edges, conditions, and approval gates.
  - Agent Management console for inspecting/editing agent definitions, tools, and schemas.
  - Live Execution Monitor with real-time WebSocket node status updates, inter-agent message stream, approval checkpoint controls, and Markdown report preview/download.
  - Execution History, Usage Analytics, and Provider Settings (dark/light themes, encrypted API key storage).

### 1.2 Non-Functional Requirements
- **Security**: No API keys in frontend bundles; AES-256-GCM / Fernet encryption at rest for user-configured LLM API keys; strict input validation via Pydantic v2; rate limiting; SSRF protection on web tools; ownership enforcement on all endpoints.
- **Reliability**: Persistent execution checkpoints in SQL database so interrupted or failed workflows can resume without losing completed agent work.
- **Maintainability**: Clean separation between API routers, service layer, LangGraph orchestration engine, LLM provider adapters, and SQLAlchemy repositories.
- **Portability**: PostgreSQL (+ optional pgvector / ChromaDB semantic memory) for production and Docker Compose deployment, with zero-setup SQLite support for local development and automated CI tests.

---

## 2. Multi-Agent Architecture

```mermaid
flowchart TB
    UI["React + Vite + React Flow UI"]
    WS["WebSocket Hub (/ws/executions/{id})"]
    API["FastAPI REST API + Auth + Rate Limiter"]
    SVC["Workflow & Execution Services"]
    LG["LangGraph StateGraph Orchestrator"]
    MEM["Semantic Memory (ChromaDB / pgvector)"]
    TOOLS["Sandboxed Agent Tools (Web Search, Fetch, Python Math, Memory)"]
    LLM["Configurable LLM Adapter (Gemini / OpenAI)"]
    DB[("PostgreSQL / SQLite")]

    UI <-->|HTTPS / JSON| API
    UI <-->|Real-Time Events| WS
    API --> SVC
    SVC --> DB
    SVC --> LG
    LG --> LLM
    LG --> TOOLS
    LG --> MEM
    LG -->|State & Step Events| WS
    LG -->|Checkpoints & Artifacts| DB
```

### Agent Collaboration Flow

```mermaid
stateDiagram-v2
    [*] --> Planner
    Planner --> Research: Subtasks & Search Plan
    Research --> Analysis: Collected Evidence & Citations
    Analysis --> Writer: Comparative Insights & Metrics
    Writer --> ApprovalGate: Draft Report (if HITL enabled)
    ApprovalGate --> Reviewer: Human Approved
    ApprovalGate --> Writer: Human Requested Edits
    Writer --> Reviewer: Draft Report (no HITL)
    Reviewer --> [*]: Approved (Quality >= Threshold)
    Reviewer --> Writer: Revision Needed (rev < max_revisions)
    Reviewer --> Research: Missing Facts (rev < max_revisions)
```

---

## 3. Agent Responsibilities & Schemas

| Agent | Role | Core Responsibilities | Tools | Output Schema |
| :--- | :--- | :--- | :--- | :--- |
| **Planner Agent** | `planner` | Understand user prompt, decompose into ordered subtasks, assign target agents, define success criteria. | `memory_search` | `PlanOutput(objective, subtasks[], success_criteria[])` |
| **Research Agent** | `research` | Execute web/knowledge searches, gather factual data, organize sources with citations. | `web_search`, `web_fetch`, `memory_search`, `memory_store` | `ResearchOutput(findings[], sources[], gaps[])` |
| **Analysis Agent** | `analysis` | Synthesize research data, compare entities/products/business models, compute metrics, identify risks. | `calculator`, `data_compare`, `memory_search` | `AnalysisOutput(comparisons[], key_insights[], risks[], confidence)` |
| **Writer Agent** | `writer` | Transform structured plan, research, and analysis into an executive-ready Markdown report. | `memory_search` | `WriterOutput(title, executive_summary, sections[], markdown_report)` |
| **Reviewer Agent** | `reviewer` | Audit accuracy, completeness, citation grounding, and formatting; approve or route revision feedback. | `memory_search` | `ReviewOutput(verdict, score, strengths[], issues[], revision_target, feedback)` |

---

## 4. Orchestration & Communication Mechanism

1. **Shared LangGraph `WorkflowState`**:
   - Holds `execution_id`, `user_id`, `task_prompt`, `workflow_config`, `plan`, `research_notes`, `analysis_results`, `draft_report`, `final_report`, `review_feedback`, `revision_count`, `max_revisions`, `agent_messages` (structured agent-to-agent handoffs), `completed_nodes`, `current_node`, `approval_status`, `token_usage`, and `errors`.
2. **Dynamic Graph Compilation**:
   - Workflows stored as visual DAG definitions (`nodes[]`, `edges[]`) in the database are compiled dynamically into a LangGraph `StateGraph`.
   - Supports custom node ordering, conditional routing functions (`route_after_review`), and optional `approval_gate` nodes.
3. **Human Approval Checkpoints**:
   - When an execution reaches an approval checkpoint (or an agent attempts a sensitive tool call requiring approval), the orchestrator persists the full serialized `WorkflowState` to `approval_checkpoints`, sets execution status to `awaiting_approval`, and emits a WebSocket `approval_required` event.
   - Upon user decision (`approve`, `revise`, or `reject`) via `POST /api/executions/{id}/approve`, the backend resumes graph execution from the persisted state snapshot.
4. **Retry & Failure Recovery**:
   - Transient LLM/network errors trigger automatic retries (up to `max_retries` with exponential backoff).
   - If a node still fails, execution transitions to `failed` while preserving all previously completed `AgentStep` outputs and `WorkflowState` checkpoint.
   - Calling `POST /api/executions/{id}/retry` resumes execution from the failed node without re-running completed upstream agents.

---

## 5. Database Schema & Relationships

```mermaid
erDiagram
    USERS ||--o{ AGENTS : owns
    USERS ||--o{ WORKFLOWS : owns
    USERS ||--o{ WORKFLOW_EXECUTIONS : triggers
    USERS ||--o{ PROVIDER_CONFIGS : configures
    USERS ||--o{ USAGE_LOGS : generates
    WORKFLOWS ||--o{ WORKFLOW_EXECUTIONS : runs
    WORKFLOW_EXECUTIONS ||--o{ AGENT_STEPS : records
    WORKFLOW_EXECUTIONS ||--o{ APPROVAL_CHECKPOINTS : pauses_at
    AGENTS ||--o{ AGENT_STEPS : executes

    USERS {
        uuid id PK
        string email UK
        string full_name
        string password_hash
        boolean is_active
        datetime created_at
    }
    AGENTS {
        uuid id PK
        uuid user_id FK
        string name
        string role
        text description
        text system_instructions
        json available_tools
        json input_schema
        json output_schema
        string status
        boolean is_default
    }
    WORKFLOWS {
        uuid id PK
        uuid user_id FK
        string name
        text description
        json graph_definition
        json config
        boolean is_template
        datetime updated_at
    }
    WORKFLOW_EXECUTIONS {
        uuid id PK
        uuid workflow_id FK
        uuid user_id FK
        text input_prompt
        string status
        json state_snapshot
        text final_report
        integer total_tokens
        float estimated_cost_usd
        integer duration_ms
        text error_message
        datetime started_at
        datetime completed_at
    }
    AGENT_STEPS {
        uuid id PK
        uuid execution_id FK
        uuid agent_id FK
        string node_id
        string agent_name
        string agent_role
        string status
        integer attempt
        json input_payload
        json output_payload
        json tool_calls
        integer tokens_used
        integer duration_ms
        text error_message
        datetime started_at
        datetime completed_at
    }
    APPROVAL_CHECKPOINTS {
        uuid id PK
        uuid execution_id FK
        string node_id
        string title
        text summary
        json payload_preview
        string status
        text reviewer_comment
        datetime decided_at
    }
    PROVIDER_CONFIGS {
        uuid id PK
        uuid user_id FK
        string provider
        string model_name
        text encrypted_api_key
        string base_url
        boolean is_default
    }
    USAGE_LOGS {
        uuid id PK
        uuid user_id FK
        uuid execution_id FK
        string provider
        string model_name
        integer prompt_tokens
        integer completion_tokens
        float cost_usd
        datetime created_at
    }
```

---

## 6. REST API & WebSocket Specification

### REST Endpoints
- `POST /api/auth/register` — Register user and seed default 5 specialized agents + starter workflow templates.
- `POST /api/auth/login` — Authenticate and return JWT bearer token + user profile.
- `POST /api/auth/logout` — Revoke active JWT jti in server revocation store.
- `GET /api/auth/me` — Get current authenticated user.
- `GET /api/agents` | `POST /api/agents` | `GET /api/agents/{id}` | `PATCH /api/agents/{id}` | `DELETE /api/agents/{id}`
- `GET /api/workflows` | `POST /api/workflows` | `GET /api/workflows/{id}` | `PATCH /api/workflows/{id}` | `DELETE /api/workflows/{id}`
- `POST /api/workflows/{id}/execute` — Start async workflow execution (returns `execution_id`).
- `POST /api/executions/quick-run` — Autonomous single-prompt launch using the user's default multi-agent graph.
- `GET /api/executions` | `GET /api/executions/{id}` | `DELETE /api/executions/{id}`
- `POST /api/executions/{id}/approve` — Submit human decision (`approve`, `revise`, `reject`) for paused checkpoint.
- `POST /api/executions/{id}/retry` — Resume failed/interrupted execution from last checkpoint.
- `POST /api/executions/{id}/cancel` — Cancel an active execution.
- `GET /api/executions/{id}/export` — Download final combined report as `.md`.
- `GET /api/settings/providers` | `PUT /api/settings/providers` | `DELETE /api/settings/providers/{provider}`
- `GET /api/usage/summary` — Token usage, cost breakdown, execution success rates, and agent performance stats.
- `GET /api/health` — Readiness/liveness check.

### WebSocket Protocol
- `WS /api/ws/executions/{execution_id}?token=<jwt>`
- Server emits typed JSON frames:
  - `execution_started`
  - `node_started`
  - `agent_message` (agent-to-agent handoffs & reasoning summaries)
  - `tool_called`
  - `node_completed`
  - `node_failed`
  - `approval_required`
  - `execution_completed`
  - `execution_failed`

---

## 7. Authentication, Authorization & Security
- **Password Security**: `bcrypt` via `passlib` / `bcrypt` directly (12 rounds).
- **JWT**: HS256 signed tokens with `sub`, `jti`, `exp`, `iat`; token revocation tracked on logout.
- **Ownership Enforcement**: Every database query filters by `user_id == current_user.id` and returns `404`/`403` on unauthorized access.
- **Secret Protection**: User LLM API keys are encrypted with Fernet (derived from `SECRET_KEY`) before DB persistence. API responses return only `has_api_key: bool` and `key_hint: "...xxxx"`.
- **Tool Safety**: Web fetch blocks private/loopback IP ranges (SSRF protection) and enforces timeouts & response size caps. Calculator uses AST-parsed safe math evaluation (no `eval`/`exec`). Sensitive tool execution requires human approval.
- **Rate Limiting**: Sliding-window per-IP / per-user rate limiter on auth and execution endpoints.

---

## 8. Frontend Component Architecture

```text
frontend/src/
├── api/            # Typed Axios/fetch client, auth interceptor, WebSocket client
├── store/          # Zustand stores (authStore, themeStore, executionStore)
├── types/          # TypeScript interfaces matching backend Pydantic schemas
├── components/
│   ├── layout/     # AppShell, Sidebar, TopBar, ThemeToggle
│   ├── workflow/   # React Flow GraphCanvas, AgentNode, ApprovalNode, NodeConfigPanel
│   ├── execution/  # LiveMonitor, StepTimeline, AgentMessageFeed, ApprovalModal, ReportViewer
│   ├── agents/     # AgentCard, AgentEditorModal, SchemaViewer
│   └── common/     # StatusBadge, MetricCard, EmptyState, Toast
└── pages/
    ├── LoginPage.tsx
    ├── RegisterPage.tsx
    ├── OverviewPage.tsx
    ├── WorkflowBuilderPage.tsx
    ├── AgentsPage.tsx
    ├── ExecutionsPage.tsx
    ├── ExecutionDetailPage.tsx
    ├── UsagePage.tsx
    └── SettingsPage.tsx
```

---

## 9. Development Roadmap
1. **Phase 1**: Project scaffolding, config, `.gitignore`, `.env.example`, database models, auth & security middleware.
2. **Phase 2**: LLM provider adapters (Gemini, OpenAI), sandboxed agent tools, semantic memory store, and LangGraph multi-agent orchestrator.
3. **Phase 3**: FastAPI REST routes, WebSocket event hub, background execution runner, retry/recovery, and approval checkpointing.
4. **Phase 4**: React + TypeScript + Tailwind + React Flow SaaS frontend with all 7 dashboard views and real-time WebSocket updates.
5. **Phase 5**: Comprehensive Pytest + Vitest test suites, live end-to-end verification, screenshot capture, Docker & GitHub Actions CI, and GitHub deployment.
