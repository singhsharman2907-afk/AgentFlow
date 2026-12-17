"""Default specialized agents and starter workflow templates."""

from __future__ import annotations

from typing import Any

DEFAULT_AGENTS: list[dict[str, Any]] = [
    {
        "name": "Planner Agent",
        "role": "planner",
        "description": "Decomposes complex user objectives into structured, actionable subtasks with clear ownership and success criteria.",
        "system_instructions": (
            "You are the Planner Agent in AgentFlow. Analyze the user's objective, break it down into "
            "3-6 well-scoped subtasks, assign each subtask to the appropriate specialized agent role "
            "(research, analysis, writer, reviewer), define concrete search queries and evaluation "
            "criteria, and return strictly structured JSON."
        ),
        "available_tools": ["memory_search"],
        "input_schema": {
            "type": "object",
            "required": ["task_prompt"],
            "properties": {
                "task_prompt": {"type": "string", "description": "Primary user objective"},
            },
        },
        "output_schema": {
            "type": "object",
            "required": ["objective", "subtasks", "success_criteria"],
            "properties": {
                "objective": {"type": "string"},
                "subtasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "title": {"type": "string"},
                            "assigned_role": {"type": "string"},
                            "instructions": {"type": "string"},
                        },
                    },
                },
                "search_queries": {"type": "array", "items": {"type": "string"}},
                "success_criteria": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "Research Agent",
        "role": "research",
        "description": "Gathers verifiable facts, market intelligence, and primary sources using web search, fetch, and semantic memory.",
        "system_instructions": (
            "You are the Research Agent in AgentFlow. Using the Planner's subtasks and search queries, "
            "call available research tools (web_search, web_fetch, memory_search) to gather concrete, "
            "up-to-date evidence. Record sources with URLs, note any information gaps, and store key "
            "findings in semantic memory for downstream agents."
        ),
        "available_tools": ["web_search", "web_fetch", "memory_search", "memory_store"],
        "input_schema": {
            "type": "object",
            "required": ["task_prompt", "plan"],
            "properties": {
                "task_prompt": {"type": "string"},
                "plan": {"type": "object"},
            },
        },
        "output_schema": {
            "type": "object",
            "required": ["findings", "sources", "gaps"],
            "properties": {
                "findings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "topic": {"type": "string"},
                            "summary": {"type": "string"},
                            "evidence": {"type": "string"},
                        },
                    },
                },
                "sources": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "url": {"type": "string"},
                        },
                    },
                },
                "gaps": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "Analysis Agent",
        "role": "analysis",
        "description": "Synthesizes research findings into structured comparisons, business model evaluations, quantitative metrics, and strategic insights.",
        "system_instructions": (
            "You are the Analysis Agent in AgentFlow. Examine the Research Agent's findings critically. "
            "Build structured side-by-side comparisons (products, pricing, differentiation, business models), "
            "verify numerical claims with the calculator tool when applicable, highlight risks, and "
            "produce actionable insights."
        ),
        "available_tools": ["calculator", "memory_search"],
        "input_schema": {
            "type": "object",
            "required": ["task_prompt", "research_notes"],
            "properties": {
                "task_prompt": {"type": "string"},
                "research_notes": {"type": "object"},
            },
        },
        "output_schema": {
            "type": "object",
            "required": ["comparisons", "key_insights", "risks", "confidence_score"],
            "properties": {
                "comparisons": {"type": "array", "items": {"type": "object"}},
                "key_insights": {"type": "array", "items": {"type": "string"}},
                "risks": {"type": "array", "items": {"type": "string"}},
                "confidence_score": {"type": "number"},
            },
        },
    },
    {
        "name": "Writer Agent",
        "role": "writer",
        "description": "Authors polished, executive-ready Markdown reports with structured tables, citations, and clear recommendations.",
        "system_instructions": (
            "You are the Writer Agent in AgentFlow. Synthesize the Plan, Research findings, and Analysis "
            "into a clear, rigorous, executive-ready Markdown report. Include an Executive Summary, "
            "structured Markdown comparison tables, business model analysis, risks, and recommendations. "
            "If Reviewer feedback is provided, address every issue raised."
        ),
        "available_tools": ["memory_search"],
        "input_schema": {
            "type": "object",
            "required": ["task_prompt", "plan", "research_notes", "analysis_results"],
            "properties": {
                "task_prompt": {"type": "string"},
                "plan": {"type": "object"},
                "research_notes": {"type": "object"},
                "analysis_results": {"type": "object"},
                "review_feedback": {"type": "object"},
            },
        },
        "output_schema": {
            "type": "object",
            "required": ["title", "executive_summary", "markdown_report"],
            "properties": {
                "title": {"type": "string"},
                "executive_summary": {"type": "string"},
                "sections": {"type": "array", "items": {"type": "string"}},
                "markdown_report": {"type": "string"},
            },
        },
    },
    {
        "name": "Reviewer Agent",
        "role": "reviewer",
        "description": "Evaluates draft reports for factual grounding, completeness, analytical depth, and clarity; approves or triggers targeted revisions.",
        "system_instructions": (
            "You are the Reviewer Agent in AgentFlow. Critically audit the Writer Agent's draft report "
            "against the Planner's success criteria and Research evidence. Check for unsupported claims, "
            "missing sections, weak comparisons, or formatting errors. Return verdict='approved' if the "
            "report meets high professional standards (score >= 0.8), or verdict='needs_revision' with "
            "specific actionable feedback and revision_target ('writer' or 'research')."
        ),
        "available_tools": ["memory_search"],
        "input_schema": {
            "type": "object",
            "required": ["task_prompt", "draft_report", "plan"],
            "properties": {
                "task_prompt": {"type": "string"},
                "draft_report": {"type": "string"},
                "plan": {"type": "object"},
            },
        },
        "output_schema": {
            "type": "object",
            "required": ["verdict", "score", "strengths", "issues", "feedback"],
            "properties": {
                "verdict": {"type": "string", "enum": ["approved", "needs_revision"]},
                "score": {"type": "number"},
                "strengths": {"type": "array", "items": {"type": "string"}},
                "issues": {"type": "array", "items": {"type": "string"}},
                "revision_target": {"type": "string", "enum": ["writer", "research"]},
                "feedback": {"type": "string"},
            },
        },
    },
]


def build_default_workflows() -> list[dict[str, Any]]:
    """Return starter workflow definitions compatible with React Flow & LangGraph."""
    return [
        {
            "name": "Autonomous Research & Executive Report",
            "description": (
                "Flagship 5-agent pipeline: Planner decomposes the task, Research gathers verified facts, "
                "Analysis compares products & business models, Writer drafts the Markdown report, and "
                "Reviewer audits quality with conditional revision routing."
            ),
            "is_template": True,
            "config": {
                "require_human_approval": False,
                "max_revisions": 2,
                "max_retries": 2,
            },
            "graph_definition": {
                "nodes": [
                    {
                        "id": "planner",
                        "type": "agent",
                        "position": {"x": 60, "y": 180},
                        "data": {"label": "Planner Agent", "role": "planner"},
                    },
                    {
                        "id": "research",
                        "type": "agent",
                        "position": {"x": 300, "y": 180},
                        "data": {"label": "Research Agent", "role": "research"},
                    },
                    {
                        "id": "analysis",
                        "type": "agent",
                        "position": {"x": 540, "y": 180},
                        "data": {"label": "Analysis Agent", "role": "analysis"},
                    },
                    {
                        "id": "writer",
                        "type": "agent",
                        "position": {"x": 780, "y": 180},
                        "data": {"label": "Writer Agent", "role": "writer"},
                    },
                    {
                        "id": "approval_gate",
                        "type": "approval",
                        "position": {"x": 1020, "y": 180},
                        "data": {
                            "label": "Human Review Gate",
                            "role": "approval",
                            "optional": True,
                        },
                    },
                    {
                        "id": "reviewer",
                        "type": "agent",
                        "position": {"x": 1260, "y": 180},
                        "data": {"label": "Reviewer Agent", "role": "reviewer"},
                    },
                ],
                "edges": [
                    {"id": "e-plan-res", "source": "planner", "target": "research", "label": "Subtasks"},
                    {"id": "e-res-ana", "source": "research", "target": "analysis", "label": "Evidence"},
                    {"id": "e-ana-wri", "source": "analysis", "target": "writer", "label": "Insights"},
                    {"id": "e-wri-app", "source": "writer", "target": "approval_gate", "label": "Draft"},
                    {"id": "e-app-rev", "source": "approval_gate", "target": "reviewer", "label": "Approved"},
                    {
                        "id": "e-rev-wri",
                        "source": "reviewer",
                        "target": "writer",
                        "label": "Revise Draft",
                        "condition": "needs_revision",
                    },
                ],
            },
        },
        {
            "name": "Human-Approved Strategic Brief",
            "description": (
                "Multi-agent research and synthesis workflow with mandatory human approval checkpoint "
                "prior to final quality review and report publication."
            ),
            "is_template": True,
            "config": {
                "require_human_approval": True,
                "max_revisions": 1,
                "max_retries": 2,
            },
            "graph_definition": {
                "nodes": [
                    {
                        "id": "planner",
                        "type": "agent",
                        "position": {"x": 80, "y": 180},
                        "data": {"label": "Planner Agent", "role": "planner"},
                    },
                    {
                        "id": "research",
                        "type": "agent",
                        "position": {"x": 340, "y": 180},
                        "data": {"label": "Research Agent", "role": "research"},
                    },
                    {
                        "id": "analysis",
                        "type": "agent",
                        "position": {"x": 600, "y": 180},
                        "data": {"label": "Analysis Agent", "role": "analysis"},
                    },
                    {
                        "id": "writer",
                        "type": "agent",
                        "position": {"x": 860, "y": 180},
                        "data": {"label": "Writer Agent", "role": "writer"},
                    },
                    {
                        "id": "approval_gate",
                        "type": "approval",
                        "position": {"x": 1120, "y": 180},
                        "data": {"label": "Approval Checkpoint", "role": "approval"},
                    },
                    {
                        "id": "reviewer",
                        "type": "agent",
                        "position": {"x": 1380, "y": 180},
                        "data": {"label": "Reviewer Agent", "role": "reviewer"},
                    },
                ],
                "edges": [
                    {"id": "e1", "source": "planner", "target": "research", "label": "Plan"},
                    {"id": "e2", "source": "research", "target": "analysis", "label": "Findings"},
                    {"id": "e3", "source": "analysis", "target": "writer", "label": "Analysis"},
                    {"id": "e4", "source": "writer", "target": "approval_gate", "label": "Checkpoint"},
                    {"id": "e5", "source": "approval_gate", "target": "reviewer", "label": "Verify"},
                ],
            },
        },
    ]
