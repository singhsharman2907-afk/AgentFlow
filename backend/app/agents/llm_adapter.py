"""Configurable LLM provider adapter supporting Gemini, OpenAI, tool calling, and structured outputs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.exceptions import AppError

# ---------------------------------------------------------------------------
# Structured Agent Output Schemas (Pydantic)
# ---------------------------------------------------------------------------


class SubtaskItem(BaseModel):
    id: str
    title: str
    assigned_role: str
    instructions: str


class PlanOutput(BaseModel):
    objective: str
    subtasks: list[SubtaskItem] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    success_criteria: list[str] = Field(default_factory=list)


class FindingItem(BaseModel):
    topic: str
    summary: str
    evidence: str = ""


class SourceItem(BaseModel):
    title: str
    url: str = ""


class ResearchOutput(BaseModel):
    findings: list[FindingItem] = Field(default_factory=list)
    sources: list[SourceItem] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class ComparisonItem(BaseModel):
    entity: str
    category: str = ""
    product_summary: str = ""
    business_model: str = ""
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)


class AnalysisOutput(BaseModel):
    comparisons: list[ComparisonItem] = Field(default_factory=list)
    key_insights: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    confidence_score: float = Field(default=0.85, ge=0.0, le=1.0)


class WriterOutput(BaseModel):
    title: str
    executive_summary: str
    sections: list[str] = Field(default_factory=list)
    markdown_report: str


class ReviewOutput(BaseModel):
    verdict: str = Field(default="approved")  # approved | needs_revision
    score: float = Field(default=0.9, ge=0.0, le=1.0)
    strengths: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    revision_target: str = Field(default="writer")  # writer | research
    feedback: str = ""


class GenericAgentOutput(BaseModel):
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)


ROLE_OUTPUT_MODELS: dict[str, type[BaseModel]] = {
    "planner": PlanOutput,
    "research": ResearchOutput,
    "analysis": AnalysisOutput,
    "writer": WriterOutput,
    "reviewer": ReviewOutput,
    "custom": GenericAgentOutput,
}


@dataclass
class LLMInvocationResult:
    output: dict[str, Any]
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    provider: str
    model_name: str
    raw_text: str = ""


class LLMAdapterProtocol(Protocol):
    async def run_agent(
        self,
        *,
        role: str,
        system_instructions: str,
        user_payload: dict[str, Any],
        tools: list[StructuredTool],
        provider: str,
        model_name: str,
        api_key: str,
        base_url: str = "",
    ) -> LLMInvocationResult: ...


MODEL_PRICING_PER_1K: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.00015, 0.0006),
    "gemini-2.5-pro": (0.00125, 0.005),
    "gemini-2.0-flash": (0.0001, 0.0004),
    "gpt-4o-mini": (0.00015, 0.0006),
    "gpt-4o": (0.0025, 0.01),
    "gpt-4.1-mini": (0.0004, 0.0016),
}


def estimate_cost_usd(model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_1K.get(model_name, (0.0005, 0.0015))
    return round((prompt_tokens / 1000.0) * in_rate + (completion_tokens / 1000.0) * out_rate, 6)


def _extract_json_block(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


class LangChainLLMAdapter:
    """Production LLM adapter using LangChain Google Gemini and OpenAI chat models."""

    def _build_chat_model(
        self,
        provider: str,
        model_name: str,
        api_key: str,
        base_url: str = "",
    ) -> BaseChatModel:
        settings = get_settings()
        timeout = settings.AGENT_TIMEOUT_SECONDS

        if provider == "gemini":
            if not api_key:
                raise AppError(
                    "Gemini API key is not configured. Add GEMINI_API_KEY in .env or configure it in Settings.",
                    status_code=400,
                    code="missing_api_key",
                )
            return ChatGoogleGenerativeAI(
                model=model_name or "gemini-2.5-flash",
                google_api_key=api_key,
                temperature=0.2,
                timeout=timeout,
            )

        if provider == "openai":
            if not api_key and not base_url:
                raise AppError(
                    "OpenAI API key is not configured. Add OPENAI_API_KEY in .env or configure it in Settings.",
                    status_code=400,
                    code="missing_api_key",
                )
            kwargs: dict[str, Any] = {
                "model": model_name or "gpt-4o-mini",
                "api_key": api_key or "local-key",
                "temperature": 0.2,
                "timeout": timeout,
            }
            if base_url:
                kwargs["base_url"] = base_url
            return ChatOpenAI(**kwargs)

        raise AppError(f"Unsupported LLM provider: {provider}", status_code=400, code="unsupported_provider")

    async def run_agent(
        self,
        *,
        role: str,
        system_instructions: str,
        user_payload: dict[str, Any],
        tools: list[StructuredTool],
        provider: str,
        model_name: str,
        api_key: str,
        base_url: str = "",
    ) -> LLMInvocationResult:
        llm = self._build_chat_model(provider=provider, model_name=model_name, api_key=api_key, base_url=base_url)
        output_model = ROLE_OUTPUT_MODELS.get(role, GenericAgentOutput)
        schema_json = json.dumps(output_model.model_json_schema(), indent=2)

        system_prompt = (
            f"{system_instructions}\n\n"
            "You MUST respond with valid JSON conforming strictly to this schema:\n"
            f"{schema_json}\n"
            "Do not wrap explanations outside JSON once you have finished calling tools."
        )
        messages: list[BaseMessage] = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=json.dumps(user_payload, ensure_ascii=False, default=str)),
        ]

        total_prompt = 0
        total_completion = 0
        tool_map = {tool.name: tool for tool in tools}
        bound_llm = llm.bind_tools(tools) if tools else llm

        final_ai_message: AIMessage | None = None
        max_rounds = 4 if tools else 1

        for _ in range(max_rounds):
            ai_msg = await bound_llm.ainvoke(messages)
            if not isinstance(ai_msg, AIMessage):
                ai_msg = AIMessage(content=str(ai_msg))
            messages.append(ai_msg)

            usage = getattr(ai_msg, "usage_metadata", None) or {}
            total_prompt += int(usage.get("input_tokens", 0) or 0)
            total_completion += int(usage.get("output_tokens", 0) or 0)

            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if not tool_calls:
                final_ai_message = ai_msg
                break

            for tc in tool_calls:
                t_name = tc.get("name", "")
                t_args = tc.get("args", {}) or {}
                t_id = tc.get("id", t_name)
                tool = tool_map.get(t_name)
                if not tool:
                    tool_output = f"Unauthorized or unknown tool: {t_name}"
                else:
                    try:
                        tool_output = str(await tool.ainvoke(t_args))
                    except Exception as exc:
                        tool_output = f"Tool execution error: {exc}"
                messages.append(ToolMessage(content=tool_output, tool_call_id=t_id))
        else:
            # Force final structured synthesis after exhausting tool rounds
            structured_llm = llm.with_structured_output(output_model)
            parsed = await structured_llm.ainvoke(messages)
            if isinstance(parsed, BaseModel):
                data = parsed.model_dump()
            else:
                data = output_model.model_validate(parsed).model_dump()
            return LLMInvocationResult(
                output=data,
                prompt_tokens=total_prompt or 450,
                completion_tokens=total_completion or 350,
                cost_usd=estimate_cost_usd(model_name, total_prompt or 450, total_completion or 350),
                provider=provider,
                model_name=model_name,
                raw_text=json.dumps(data),
            )

        raw_content = final_ai_message.content if final_ai_message else ""
        if isinstance(raw_content, list):
            raw_text = "\n".join(
                part.get("text", "") if isinstance(part, dict) else str(part) for part in raw_content
            )
        else:
            raw_text = str(raw_content)

        try:
            parsed_dict = _extract_json_block(raw_text)
            validated = output_model.model_validate(parsed_dict)
            output_data = validated.model_dump()
        except Exception:
            # Second pass using provider structured output extraction
            structured_llm = llm.with_structured_output(output_model)
            parsed_obj = await structured_llm.ainvoke(
                messages
                + [HumanMessage(content="Convert your final answer strictly into the required JSON schema.")]
            )
            if isinstance(parsed_obj, BaseModel):
                output_data = parsed_obj.model_dump()
            else:
                output_data = output_model.model_validate(parsed_obj).model_dump()

        if total_prompt == 0:
            total_prompt = max(120, len(json.dumps(user_payload)) // 4)
        if total_completion == 0:
            total_completion = max(100, len(json.dumps(output_data)) // 4)

        return LLMInvocationResult(
            output=output_data,
            prompt_tokens=total_prompt,
            completion_tokens=total_completion,
            cost_usd=estimate_cost_usd(model_name, total_prompt, total_completion),
            provider=provider,
            model_name=model_name,
            raw_text=raw_text,
        )
