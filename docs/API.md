# AgentFlow — REST & WebSocket API Reference

Base URL: `/api`

All endpoints except `/api/health`, `/api/auth/register`, and `/api/auth/login` require an `Authorization: Bearer <jwt>` header.

---

## Authentication

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Register a user and seed 5 core agents + 2 starter workflows |
| `POST` | `/api/auth/login` | Authenticate user and return JWT bearer token |
| `POST` | `/api/auth/logout` | Revoke active JWT `jti` on the server |
| `GET` | `/api/auth/me` | Return authenticated user profile |

---

## Agents

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/agents` | List all user-owned specialized and custom agents |
| `POST` | `/api/agents` | Create a custom agent with role, instructions, tools, and schemas |
| `GET` | `/api/agents/{agent_id}` | Fetch agent details (ownership enforced) |
| `PATCH` | `/api/agents/{agent_id}` | Update agent instructions, tools, status, or schemas |
| `DELETE` | `/api/agents/{agent_id}` | Delete an agent |

---

## Workflows

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/workflows` | List user workflows |
| `POST` | `/api/workflows` | Create a workflow with React Flow `graph_definition` and `config` |
| `GET` | `/api/workflows/{workflow_id}` | Fetch workflow definition |
| `PATCH` | `/api/workflows/{workflow_id}` | Update workflow graph, name, description, or retry/approval config |
| `DELETE` | `/api/workflows/{workflow_id}` | Delete a workflow |
| `POST` | `/api/workflows/{workflow_id}/execute` | Start asynchronous LangGraph workflow execution (`202 Accepted`) |

---

## Executions, HITL Approval & Export

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/executions` | List recent workflow executions |
| `POST` | `/api/executions/quick-run` | Execute a task prompt using the default multi-agent pipeline |
| `GET` | `/api/executions/{execution_id}` | Inspect execution status, `AgentStep` logs, checkpoints, and report |
| `POST` | `/api/executions/{execution_id}/approve` | Submit `approve`, `revise`, or `reject` decision at checkpoint |
| `POST` | `/api/executions/{execution_id}/retry` | Resume failed/cancelled execution from last saved checkpoint |
| `POST` | `/api/executions/{execution_id}/cancel` | Cancel a running execution |
| `DELETE` | `/api/executions/{execution_id}` | Delete execution history record |
| `GET` | `/api/executions/{execution_id}/export` | Download combined final report as Markdown (`.md`) |

---

## Settings, Usage & Health

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/settings/providers` | List Gemini/OpenAI provider configurations (keys masked) |
| `PUT` | `/api/settings/providers` | Encrypt and persist provider API key, model, and base URL |
| `DELETE` | `/api/settings/providers/{provider}` | Remove stored API key for provider |
| `GET` | `/api/usage/summary` | Aggregate token usage, cost, duration, and per-agent breakdown |
| `GET` | `/api/health` | Service health check |

---

## Real-Time WebSocket

- **Endpoint**: `WS /api/ws/executions/{execution_id}?token=<jwt>`
- **Emitted Events**: `connected`, `execution_started`, `node_started`, `tool_called`, `agent_message`, `node_completed`, `node_failed`, `approval_required`, `execution_completed`, `execution_failed`.
