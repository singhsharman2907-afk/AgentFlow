"""LangGraph multi-agent workflow compiler and orchestrator."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.llm_adapter import LangChainLLMAdapter, LLMAdapterProtocol
from app.agents.tools import build_agent_tools
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.agent import Agent
from app.models.settings import UsageLog
from app.models.workflow import AgentStep, ApprovalCheckpoint, WorkflowExecution


def utcnow() -> datetime:
    return datetime.now(UTC)


class WorkflowState(TypedDict, total=False):
    execution_id: str
    user_id: str
    task_prompt: str
    plan: dict[str, Any]
    research_notes: dict[str, Any]
    analysis_results: dict[str, Any]
    draft_report: str
    final_report: str
    review_feedback: dict[str, Any]
    revision_count: int
    max_revisions: int
    agent_messages: list[dict[str, Any]]
    completed_nodes: list[str]
    node_outputs: dict[str, Any]
    current_node: str
    require_human_approval: bool
    approval_status: str  # none | pending | approved | revise | rejected
    approval_comment: str
    paused_for_approval: bool
    revision_target_node: str
    error_message: str


EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]


def _is_non_retryable(exc: Exception) -> bool:
    if isinstance(exc, AppError) and exc.code in {"missing_api_key", "unsupported_provider", "forbidden"}:
        return True
    msg = str(exc).lower()
    return any(token in msg for token in ("invalid api key", "incorrect api key", "authentication", "401", "403"))


class WorkflowOrchestrator:
    """Compiles visual React Flow DAGs into LangGraph StateGraphs and executes them with persistence."""

    def __init__(self, llm_adapter: LLMAdapterProtocol | None = None) -> None:
        self.llm_adapter = llm_adapter or LangChainLLMAdapter()

    async def execute(
        self,
        *,
        db: AsyncSession,
        execution: WorkflowExecution,
        graph_definition: dict[str, Any],
        workflow_config: dict[str, Any],
        agents_by_role: dict[str, Agent],
        agents_by_id: dict[str, Agent],
        provider: str,
        model_name: str,
        api_key: str,
        base_url: str = "",
        emit_event: EventCallback | None = None,
        resume_state: dict[str, Any] | None = None,
    ) -> WorkflowExecution:
        settings = get_settings()
        nodes_raw: list[dict[str, Any]] = graph_definition.get("nodes", [])
        edges_raw: list[dict[str, Any]] = graph_definition.get("edges", [])

        if not nodes_raw:
            raise AppError("Workflow graph has no nodes", status_code=400, code="invalid_workflow")

        node_map = {n["id"]: n for n in nodes_raw}
        max_revisions = int(workflow_config.get("max_revisions", settings.MAX_WORKFLOW_REVISIONS))
        max_retries = int(workflow_config.get("max_retries", settings.MAX_NODE_RETRIES))
        require_approval = bool(workflow_config.get("require_human_approval", False))

        initial_state: WorkflowState = {
            "execution_id": execution.id,
            "user_id": execution.user_id,
            "task_prompt": execution.input_prompt,
            "plan": {},
            "research_notes": {},
            "analysis_results": {},
            "draft_report": "",
            "final_report": "",
            "review_feedback": {},
            "revision_count": 0,
            "max_revisions": max_revisions,
            "agent_messages": [],
            "completed_nodes": [],
            "node_outputs": {},
            "current_node": "",
            "require_human_approval": require_approval,
            "approval_status": "none",
            "approval_comment": "",
            "paused_for_approval": False,
            "revision_target_node": "",
            "error_message": "",
        }
        if resume_state:
            initial_state.update(resume_state)
            initial_state["paused_for_approval"] = False
            initial_state["error_message"] = ""

        async def _emit(event_type: str, payload: dict[str, Any]) -> None:
            if emit_event:
                await emit_event(event_type, {"execution_id": execution.id, **payload})

        async def _persist_snapshot(state: WorkflowState) -> None:
            snapshot = dict(state)
            execution.state_snapshot = snapshot
            execution.current_node = state.get("current_node") or None
            await db.commit()

        def _resolve_agent(node: dict[str, Any]) -> Agent | None:
            data = node.get("data", {})
            agent_id = data.get("agent_id")
            if agent_id and agent_id in agents_by_id:
                return agents_by_id[agent_id]
            role = data.get("role") or node["id"]
            if role in agents_by_role:
                return agents_by_role[role]
            return agents_by_role.get("custom")

        def _build_node_input(role: str, state: WorkflowState, node_id: str) -> dict[str, Any]:
            base: dict[str, Any] = {
                "task_prompt": state.get("task_prompt", ""),
                "node_id": node_id,
                "previous_messages": state.get("agent_messages", [])[-6:],
            }
            if state.get("plan"):
                base["plan"] = state["plan"]
            if state.get("research_notes"):
                base["research_notes"] = state["research_notes"]
            if state.get("analysis_results"):
                base["analysis_results"] = state["analysis_results"]
            if role in {"writer", "reviewer"} and state.get("draft_report"):
                base["draft_report"] = state["draft_report"]
            if state.get("review_feedback"):
                base["review_feedback"] = state["review_feedback"]
            if state.get("approval_comment"):
                base["human_feedback"] = state["approval_comment"]
            if role == "custom":
                base["node_outputs"] = state.get("node_outputs", {})
            return base

        def _apply_role_output(role: str, node_id: str, output: dict[str, Any], state: WorkflowState) -> dict[str, Any]:
            updates: dict[str, Any] = {}
            node_outputs = dict(state.get("node_outputs", {}))
            node_outputs[node_id] = output
            updates["node_outputs"] = node_outputs

            if role == "planner":
                updates["plan"] = output
            elif role == "research":
                updates["research_notes"] = output
            elif role == "analysis":
                updates["analysis_results"] = output
            elif role == "writer":
                report = output.get("markdown_report") or output.get("executive_summary") or ""
                updates["draft_report"] = report
                updates["final_report"] = report
            elif role == "reviewer":
                updates["review_feedback"] = output
            return updates

        def make_agent_node(node: dict[str, Any]):
            node_id = node["id"]
            node_data = node.get("data", {})
            role = str(node_data.get("role") or "custom")
            agent = _resolve_agent(node)
            agent_name = agent.name if agent else str(node_data.get("label") or node_id)
            instructions = (
                node_data.get("instructions")
                or (agent.system_instructions if agent else "Complete the assigned workflow step clearly in JSON.")
            )
            allowed_tools = list(agent.available_tools) if agent else []

            async def _run_node(state: WorkflowState) -> dict[str, Any]:
                if state.get("error_message") or state.get("paused_for_approval"):
                    return {}

                completed = list(state.get("completed_nodes", []))
                is_revision_target = state.get("revision_target_node") == node_id
                if node_id in completed and not is_revision_target:
                    return {"current_node": node_id}

                input_payload = _build_node_input(role, state, node_id)
                await _emit(
                    "node_started",
                    {"node_id": node_id, "agent_name": agent_name, "agent_role": role},
                )

                last_exc: Exception | None = None
                for attempt in range(1, max_retries + 2):
                    step_start = time.perf_counter()
                    tool_log: list[dict[str, Any]] = []
                    step = AgentStep(
                        execution_id=execution.id,
                        agent_id=agent.id if agent else None,
                        node_id=node_id,
                        agent_name=agent_name,
                        agent_role=role,
                        status="running",
                        attempt=attempt,
                        input_payload=input_payload,
                    )
                    db.add(step)
                    if agent:
                        agent.status = "running"
                    execution.current_node = node_id
                    await db.commit()
                    await db.refresh(step)

                    try:
                        tools = build_agent_tools(
                            allowed_tools=allowed_tools,
                            db=db,
                            user_id=execution.user_id,
                            execution_id=execution.id,
                            tool_log=tool_log,
                        )
                        result = await self.llm_adapter.run_agent(
                            role=role,
                            system_instructions=instructions,
                            user_payload=input_payload,
                            tools=tools,
                            provider=provider,
                            model_name=model_name,
                            api_key=api_key,
                            base_url=base_url,
                        )

                        for tc in tool_log:
                            await _emit("tool_called", {"node_id": node_id, "agent_role": role, **tc})

                        duration_ms = int((time.perf_counter() - step_start) * 1000)
                        tokens_used = result.prompt_tokens + result.completion_tokens

                        step.status = "completed"
                        step.output_payload = result.output
                        step.tool_calls = tool_log
                        step.tokens_used = tokens_used
                        step.duration_ms = duration_ms
                        step.completed_at = utcnow()

                        execution.total_tokens += tokens_used
                        execution.estimated_cost_usd = round(
                            execution.estimated_cost_usd + result.cost_usd, 6
                        )

                        usage_log = UsageLog(
                            user_id=execution.user_id,
                            execution_id=execution.id,
                            agent_role=role,
                            provider=result.provider,
                            model_name=result.model_name,
                            prompt_tokens=result.prompt_tokens,
                            completion_tokens=result.completion_tokens,
                            cost_usd=result.cost_usd,
                        )
                        db.add(usage_log)
                        if agent:
                            agent.status = "idle"
                        await db.commit()

                        messages = list(state.get("agent_messages", []))
                        messages.append(
                            {
                                "from": agent_name,
                                "role": role,
                                "node_id": node_id,
                                "timestamp": utcnow().isoformat(),
                                "summary": _summarize_handoff(role, result.output),
                            }
                        )

                        if node_id not in completed:
                            completed.append(node_id)

                        next_state_updates: dict[str, Any] = {
                            "current_node": node_id,
                            "completed_nodes": completed,
                            "agent_messages": messages,
                            "revision_target_node": "",
                        }
                        next_state_updates.update(_apply_role_output(role, node_id, result.output, state))

                        merged_snapshot = {**state, **next_state_updates}
                        await _persist_snapshot(merged_snapshot)  # type: ignore[arg-type]

                        await _emit(
                            "agent_message",
                            {
                                "node_id": node_id,
                                "agent_name": agent_name,
                                "agent_role": role,
                                "summary": messages[-1]["summary"],
                            },
                        )
                        await _emit(
                            "node_completed",
                            {
                                "node_id": node_id,
                                "agent_name": agent_name,
                                "agent_role": role,
                                "tokens_used": tokens_used,
                                "duration_ms": duration_ms,
                                "output_preview": _summarize_handoff(role, result.output),
                            },
                        )
                        return next_state_updates

                    except Exception as exc:
                        last_exc = exc
                        duration_ms = int((time.perf_counter() - step_start) * 1000)
                        step.status = "failed"
                        step.tool_calls = tool_log
                        step.duration_ms = duration_ms
                        step.error_message = str(exc)
                        step.completed_at = utcnow()
                        if agent:
                            agent.status = "error" if attempt > max_retries else "idle"
                        await db.commit()

                        await _emit(
                            "node_failed",
                            {
                                "node_id": node_id,
                                "agent_name": agent_name,
                                "attempt": attempt,
                                "error": str(exc),
                            },
                        )

                        if _is_non_retryable(exc) or attempt > max_retries:
                            break
                        await asyncio.sleep(min(0.25 * (2 ** (attempt - 1)), 2.0))

                err_msg = f"Node '{agent_name}' failed: {last_exc}"
                return {"current_node": node_id, "error_message": err_msg}

            return _run_node

        def make_approval_node(node: dict[str, Any]):
            node_id = node["id"]
            node_data = node.get("data", {})
            is_optional = bool(node_data.get("optional", False))

            async def _run_approval(state: WorkflowState) -> dict[str, Any]:
                if state.get("error_message") or state.get("paused_for_approval"):
                    return {}

                completed = list(state.get("completed_nodes", []))
                if node_id in completed and state.get("approval_status") == "approved":
                    return {"current_node": node_id}

                must_pause = bool(state.get("require_human_approval", False)) or not is_optional
                if not must_pause:
                    if node_id not in completed:
                        completed.append(node_id)
                    return {"current_node": node_id, "completed_nodes": completed, "approval_status": "approved"}

                status_now = state.get("approval_status", "none")
                if status_now == "approved":
                    if node_id not in completed:
                        completed.append(node_id)
                    return {"current_node": node_id, "completed_nodes": completed, "paused_for_approval": False}

                if status_now == "revise":
                    return {
                        "current_node": node_id,
                        "paused_for_approval": False,
                        "approval_status": "none",
                        "revision_target_node": "writer",
                        "review_feedback": {
                            "verdict": "needs_revision",
                            "feedback": state.get("approval_comment") or "Human reviewer requested revisions.",
                        },
                    }

                if status_now == "rejected":
                    return {
                        "current_node": node_id,
                        "error_message": state.get("approval_comment") or "Execution rejected at human approval checkpoint.",
                    }

                # Create pending approval checkpoint and pause graph cleanly
                draft_preview = (state.get("draft_report") or "")[:1500]
                checkpoint = ApprovalCheckpoint(
                    execution_id=execution.id,
                    node_id=node_id,
                    title=str(node_data.get("label") or "Human Approval Checkpoint"),
                    summary="Review intermediate multi-agent outputs and draft report before final verification.",
                    payload_preview={
                        "draft_excerpt": draft_preview,
                        "plan_objective": state.get("plan", {}).get("objective", ""),
                        "insights": state.get("analysis_results", {}).get("key_insights", []),
                    },
                    status="pending",
                )
                db.add(checkpoint)
                await db.commit()
                await db.refresh(checkpoint)

                updates = {
                    "current_node": node_id,
                    "approval_status": "pending",
                    "paused_for_approval": True,
                }
                merged = {**state, **updates}
                await _persist_snapshot(merged)  # type: ignore[arg-type]

                await _emit(
                    "approval_required",
                    {
                        "checkpoint_id": checkpoint.id,
                        "node_id": node_id,
                        "title": checkpoint.title,
                        "summary": checkpoint.summary,
                    },
                )
                return updates

            return _run_approval

        # Compile LangGraph StateGraph
        builder = StateGraph(WorkflowState)
        for node in nodes_raw:
            nid = node["id"]
            if node.get("type") == "approval":
                builder.add_node(nid, make_approval_node(node))
            else:
                builder.add_node(nid, make_agent_node(node))

        # Partition static forward edges vs conditional revision edges
        outgoing: dict[str, list[dict[str, Any]]] = defaultdict(list)
        incoming_count: dict[str, int] = {nid: 0 for nid in node_map}
        for edge in edges_raw:
            src, tgt = edge.get("source", ""), edge.get("target", "")
            if src not in node_map or tgt not in node_map:
                continue
            outgoing[src].append(edge)
            if edge.get("condition") != "needs_revision":
                incoming_count[tgt] += 1

        entry_nodes = [nid for nid, cnt in incoming_count.items() if cnt == 0]
        entry_point = entry_nodes[0] if entry_nodes else nodes_raw[0]["id"]
        builder.set_entry_point(entry_point)

        for nid, node in node_map.items():
            node_edges = outgoing.get(nid, [])
            role = str(node.get("data", {}).get("role") or "")
            is_approval = node.get("type") == "approval"

            revision_edge = next((e for e in node_edges if e.get("condition") == "needs_revision"), None)
            forward_edges = [e for e in node_edges if e.get("condition") != "needs_revision"]
            next_forward = forward_edges[0]["target"] if forward_edges else END

            if is_approval:
                def make_approval_router(next_node: str):
                    def _route_approval(state: WorkflowState) -> str:
                        if state.get("paused_for_approval") or state.get("error_message"):
                            return "stop"
                        if state.get("revision_target_node") == "writer" and "writer" in node_map:
                            return "revise"
                        return "continue"
                    return _route_approval

                routes: dict[str, Any] = {"stop": END, "continue": next_forward}
                if "writer" in node_map:
                    routes["revise"] = "writer"
                builder.add_conditional_edges(nid, make_approval_router(next_forward), routes)

            elif revision_edge or role == "reviewer":
                rev_target = revision_edge["target"] if revision_edge else (
                    "writer" if "writer" in node_map else next_forward
                )

                def make_review_router(target_on_rev: str, forward: Any):
                    def _route_review(state: WorkflowState) -> str:
                        if state.get("error_message") or state.get("paused_for_approval"):
                            return "stop"
                        feedback = state.get("review_feedback", {})
                        verdict = str(feedback.get("verdict", "approved")).lower()
                        rev_count = int(state.get("revision_count", 0))
                        max_rev = int(state.get("max_revisions", 2))
                        if verdict == "needs_revision" and rev_count < max_rev and target_on_rev in node_map:
                            return "revise"
                        return "finish"
                    return _route_review

                # Wrap target revision increment inside router side-effect? Better: helper node or state update in reviewer!
                # Let's track revision count cleanly inside a tiny increment node if revising.
                rev_inc_node = f"__rev_inc_{nid}"
                if rev_target in node_map:
                    async def _inc_rev(
                        state: WorkflowState, t: str = rev_target, rev_nid: str = nid
                    ) -> dict[str, Any]:
                        completed = [c for c in state.get("completed_nodes", []) if c != rev_nid]
                        return {
                            "revision_count": int(state.get("revision_count", 0)) + 1,
                            "revision_target_node": t,
                            "completed_nodes": completed,
                        }

                    builder.add_node(rev_inc_node, _inc_rev)
                    builder.add_edge(rev_inc_node, rev_target)
                    builder.add_conditional_edges(
                        nid,
                        make_review_router(rev_target, next_forward),
                        {"stop": END, "revise": rev_inc_node, "finish": next_forward},
                    )
                else:
                    builder.add_conditional_edges(
                        nid,
                        make_review_router(rev_target, next_forward),
                        {"stop": END, "revise": next_forward, "finish": next_forward},
                    )
            else:
                def make_standard_router(forward: Any):
                    def _route_standard(state: WorkflowState) -> str:
                        if state.get("error_message") or state.get("paused_for_approval"):
                            return "stop"
                        return "continue"
                    return _route_standard

                builder.add_conditional_edges(
                    nid,
                    make_standard_router(next_forward),
                    {"stop": END, "continue": next_forward},
                )

        compiled_graph = builder.compile()
        run_start = time.perf_counter()

        await _emit("execution_started", {"workflow_id": execution.workflow_id, "entry_node": entry_point})

        final_state: WorkflowState = await compiled_graph.ainvoke(
            initial_state,
            config={"recursion_limit": 30},
        )

        elapsed_ms = int((time.perf_counter() - run_start) * 1000)
        execution.state_snapshot = dict(final_state)
        execution.duration_ms = (execution.duration_ms or 0) + elapsed_ms

        if final_state.get("paused_for_approval"):
            execution.status = "awaiting_approval"
            await db.commit()
            return execution

        if final_state.get("error_message"):
            execution.status = "failed"
            execution.error_message = str(final_state["error_message"])
            execution.completed_at = utcnow()
            await db.commit()
            await _emit("execution_failed", {"error": execution.error_message})
            return execution

        report = final_state.get("final_report") or final_state.get("draft_report") or _synthesize_fallback_report(final_state)
        execution.final_report = report
        execution.status = "completed"
        execution.completed_at = utcnow()
        execution.error_message = None
        await db.commit()

        await _emit(
            "execution_completed",
            {
                "status": "completed",
                "total_tokens": execution.total_tokens,
                "duration_ms": execution.duration_ms,
                "estimated_cost_usd": execution.estimated_cost_usd,
            },
        )
        return execution


def _summarize_handoff(role: str, output: dict[str, Any]) -> str:
    if role == "planner":
        count = len(output.get("subtasks", []))
        return f"Decomposed objective into {count} subtasks."
    if role == "research":
        return f"Collected {len(output.get('findings', []))} findings and {len(output.get('sources', []))} sources."
    if role == "analysis":
        return f"Evaluated {len(output.get('comparisons', []))} entities (confidence {output.get('confidence_score', 'N/A')})."
    if role == "writer":
        return f"Drafted report '{output.get('title', 'Report')}'."
    if role == "reviewer":
        return f"Review verdict: {output.get('verdict', 'approved')} (score {output.get('score', 'N/A')})."
    return str(output.get("summary") or "Completed custom agent step.")


def _synthesize_fallback_report(state: WorkflowState) -> str:
    parts = [f"# Workflow Execution Report\n\n**Task:** {state.get('task_prompt', '')}\n"]
    for nid, out in state.get("node_outputs", {}).items():
        parts.append(f"## Output: {nid}\n```json\n{out}\n```\n")
    return "\n".join(parts)
