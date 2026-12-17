"""Sandboxed tool execution layer for AgentFlow agents with permission & SSRF controls."""

from __future__ import annotations

import ast
import ipaddress
import math
import operator
import socket
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.memory import SemanticMemoryStore

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
}

SENSITIVE_TOOLS = {"external_webhook", "database_write"}


def _safe_eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        left = _safe_eval_ast(node.left)
        right = _safe_eval_ast(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Exponent too large")
        return float(_SAFE_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return float(_SAFE_OPS[type(node.op)](_safe_eval_ast(node.operand)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        args = [_safe_eval_ast(arg) for arg in node.args]
        return float(_SAFE_FUNCS[node.func.id](*args))
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_safe_eval_ast(el) for el in node.elts]  # type: ignore[return-value]
    raise ValueError("Unsupported or unsafe mathematical expression")


def safe_calculate(expression: str) -> str:
    """Safely evaluate arithmetic and math functions using Python AST."""
    try:
        parsed = ast.parse(expression.strip(), mode="eval")
        result = _safe_eval_ast(parsed)
        return str(result)
    except Exception as exc:
        return f"Calculation error: {exc}"


def validate_public_url(url: str) -> str:
    """Block SSRF against loopback, private, link-local, or non-HTTP(S) URLs."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only valid http:// or https:// URLs are permitted")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
        raise ValueError("Access to local/loopback hosts is blocked")

    try:
        infos = socket.getaddrinfo(hostname, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                raise ValueError(f"Access to non-public IP address ({ip}) is blocked")
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname: {hostname}") from exc

    return url


async def run_web_search(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """Search the public web using DuckDuckGo HTML/Instant Answer + Wikipedia fallback."""
    results: list[dict[str, str]] = []
    headers = {"User-Agent": "AgentFlow-ResearchBot/1.0"}

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=headers) as client:
        # 1. DuckDuckGo HTML Lite
        try:
            resp = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for item in soup.select(".result"):
                    link = item.select_one(".result__a")
                    snippet = item.select_one(".result__snippet")
                    if link:
                        href = link.get("href", "")
                        results.append(
                            {
                                "title": link.get_text(" ", strip=True),
                                "url": str(href),
                                "snippet": snippet.get_text(" ", strip=True) if snippet else "",
                            }
                        )
                    if len(results) >= max_results:
                        break
        except Exception:
            pass

        # 2. Wikipedia OpenSearch fallback if DDG yielded nothing
        if not results:
            try:
                wiki = await client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "opensearch",
                        "search": query,
                        "limit": max_results,
                        "namespace": 0,
                        "format": "json",
                    },
                )
                if wiki.status_code == 200:
                    data = wiki.json()
                    titles = data[1] if len(data) > 1 else []
                    descs = data[2] if len(data) > 2 else []
                    urls = data[3] if len(data) > 3 else []
                    for t, d, u in zip(titles, descs, urls, strict=False):
                        results.append({"title": t, "url": u, "snippet": d})
            except Exception:
                pass

    return results[:max_results]


async def run_web_fetch(url: str) -> dict[str, Any]:
    """Fetch and extract readable text from a public URL with SSRF protection."""
    validated = validate_public_url(url)
    headers = {"User-Agent": "AgentFlow-ResearchBot/1.0"}
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=False, headers=headers) as client:
        resp = await client.get(validated)
        resp.raise_for_status()
        content = resp.text[:150_000]
        soup = BeautifulSoup(content, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer"]):
            tag.decompose()
        title = soup.title.get_text(strip=True) if soup.title else validated
        text = " ".join(soup.get_text(" ", strip=True).split())
        return {
            "url": validated,
            "title": title[:200],
            "excerpt": text[:4000],
        }


class _WebSearchInput(BaseModel):
    query: str = Field(description="Search query string")


class _WebFetchInput(BaseModel):
    url: str = Field(description="Public http/https URL to fetch")


class _CalculatorInput(BaseModel):
    expression: str = Field(description="Safe arithmetic expression, e.g. '(120 + 80) / 2'")


class _MemorySearchInput(BaseModel):
    query: str = Field(description="Topic or keywords to look up in semantic memory")


class _MemoryStoreInput(BaseModel):
    title: str = Field(description="Short title for the stored knowledge")
    content: str = Field(description="Key facts or findings to store")


def build_agent_tools(
    allowed_tools: list[str],
    db: AsyncSession,
    user_id: str,
    execution_id: str,
    tool_log: list[dict[str, Any]],
) -> list[StructuredTool]:
    """Construct LangChain StructuredTool instances filtered strictly by agent permissions."""
    memory = SemanticMemoryStore()
    tools: list[StructuredTool] = []

    async def _web_search(query: str) -> str:
        res = await run_web_search(query)
        tool_log.append({"tool": "web_search", "input": {"query": query}, "result_count": len(res)})
        if not res:
            return "No external web results returned (network may be offline or query returned empty)."
        return "\n".join(f"- {r['title']} ({r['url']}): {r['snippet']}" for r in res)

    async def _web_fetch(url: str) -> str:
        try:
            res = await run_web_fetch(url)
            tool_log.append({"tool": "web_fetch", "input": {"url": url}, "status": "ok"})
            return f"Title: {res['title']}\nContent: {res['excerpt']}"
        except Exception as exc:
            tool_log.append({"tool": "web_fetch", "input": {"url": url}, "status": "error", "error": str(exc)})
            return f"Fetch failed: {exc}"

    def _calculator(expression: str) -> str:
        res = safe_calculate(expression)
        tool_log.append({"tool": "calculator", "input": {"expression": expression}, "output": res})
        return res

    async def _memory_search(query: str) -> str:
        hits = await memory.search(db, user_id=user_id, query=query, limit=5)
        tool_log.append({"tool": "memory_search", "input": {"query": query}, "hits": len(hits)})
        if not hits:
            return "No relevant semantic memory found."
        return "\n".join(f"[{h['title']}] (sim={h['similarity']}): {h['content']}" for h in hits)

    async def _memory_store(title: str, content: str) -> str:
        doc = await memory.store(
            db,
            user_id=user_id,
            title=title,
            content=content,
            namespace=f"exec:{execution_id}",
        )
        tool_log.append({"tool": "memory_store", "input": {"title": title}, "doc_id": doc.id})
        return f"Stored knowledge '{doc.title}' (id={doc.id})."

    registry = {
        "web_search": StructuredTool.from_function(
            coroutine=_web_search,
            name="web_search",
            description="Search the web for current information, startups, products, and citations.",
            args_schema=_WebSearchInput,
        ),
        "web_fetch": StructuredTool.from_function(
            coroutine=_web_fetch,
            name="web_fetch",
            description="Fetch and extract clean text from a public http/https URL.",
            args_schema=_WebFetchInput,
        ),
        "calculator": StructuredTool.from_function(
            func=_calculator,
            name="calculator",
            description="Evaluate safe mathematical expressions and numerical metrics.",
            args_schema=_CalculatorInput,
        ),
        "memory_search": StructuredTool.from_function(
            coroutine=_memory_search,
            name="memory_search",
            description="Search stored semantic knowledge from current and previous agent runs.",
            args_schema=_MemorySearchInput,
        ),
        "memory_store": StructuredTool.from_function(
            coroutine=_memory_store,
            name="memory_store",
            description="Persist verified findings into semantic memory for other agents.",
            args_schema=_MemoryStoreInput,
        ),
    }

    for name in allowed_tools:
        if name in SENSITIVE_TOOLS:
            continue
        if name in registry:
            tools.append(registry[name])

    return tools
