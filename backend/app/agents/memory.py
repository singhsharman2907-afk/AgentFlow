"""Persistent user-scoped semantic memory store backed by SQLAlchemy + TF-IDF cosine similarity."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.settings import MemoryDocument

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _cosine_similarity(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[t] * b[t] for t in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class SemanticMemoryStore:
    """User-isolated semantic memory store for cross-agent knowledge sharing."""

    async def store(
        self,
        db: AsyncSession,
        user_id: str,
        title: str,
        content: str,
        namespace: str = "default",
        metadata: dict[str, Any] | None = None,
    ) -> MemoryDocument:
        doc = MemoryDocument(
            user_id=user_id,
            namespace=namespace,
            title=title[:200],
            content=content,
            metadata_json=metadata or {},
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
        return doc

    async def search(
        self,
        db: AsyncSession,
        user_id: str,
        query: str,
        limit: int = 5,
        namespace: str | None = None,
    ) -> list[dict[str, Any]]:
        stmt = select(MemoryDocument).where(MemoryDocument.user_id == user_id)
        if namespace:
            stmt = stmt.where(MemoryDocument.namespace == namespace)
        stmt = stmt.order_by(MemoryDocument.created_at.desc()).limit(100)
        result = await db.execute(stmt)
        docs = result.scalars().all()
        if not docs:
            return []

        q_vec = Counter(_tokenize(query))
        scored: list[tuple[float, MemoryDocument]] = []
        for doc in docs:
            d_vec = Counter(_tokenize(f"{doc.title} {doc.content}"))
            score = _cosine_similarity(q_vec, d_vec)
            scored.append((score, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "id": doc.id,
                "title": doc.title,
                "content": doc.content[:1200],
                "namespace": doc.namespace,
                "similarity": round(score, 4),
            }
            for score, doc in scored[:limit]
            if score > 0.0
        ]
