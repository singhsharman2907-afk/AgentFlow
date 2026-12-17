from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret, mask_api_key
from app.models.settings import ProviderConfig, UsageLog
from app.models.workflow import WorkflowExecution
from app.schemas.settings import (
    ProviderConfigResponse,
    ProviderConfigUpsertRequest,
    UsageByAgentItem,
    UsageSummaryResponse,
)

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
}


async def list_provider_configs(db: AsyncSession, user_id: str) -> list[ProviderConfigResponse]:
    settings = get_settings()
    result = await db.execute(select(ProviderConfig).where(ProviderConfig.user_id == user_id))
    stored = {cfg.provider: cfg for cfg in result.scalars().all()}

    responses: list[ProviderConfigResponse] = []
    has_any_default = any(cfg.is_default for cfg in stored.values())

    for provider in ("gemini", "openai"):
        cfg = stored.get(provider)
        env_key = settings.GEMINI_API_KEY if provider == "gemini" else settings.OPENAI_API_KEY
        if cfg:
            has_key = bool(cfg.encrypted_api_key) or bool(env_key)
            hint = cfg.key_hint or (mask_api_key(env_key) if env_key else "")
            responses.append(
                ProviderConfigResponse(
                    provider=provider,
                    model_name=cfg.model_name,
                    has_api_key=has_key,
                    key_hint=hint,
                    base_url=cfg.base_url,
                    is_default=cfg.is_default,
                    using_server_env=not bool(cfg.encrypted_api_key) and bool(env_key),
                    updated_at=cfg.updated_at,
                )
            )
        else:
            responses.append(
                ProviderConfigResponse(
                    provider=provider,
                    model_name=DEFAULT_MODELS[provider],
                    has_api_key=bool(env_key),
                    key_hint=mask_api_key(env_key) if env_key else "",
                    base_url=settings.OPENAI_BASE_URL if provider == "openai" else "",
                    is_default=(not has_any_default and settings.DEFAULT_LLM_PROVIDER == provider),
                    using_server_env=bool(env_key),
                    updated_at=None,
                )
            )
    return responses


async def upsert_provider_config(
    db: AsyncSession, user_id: str, payload: ProviderConfigUpsertRequest
) -> ProviderConfigResponse:
    if payload.is_default:
        existing_all = await db.execute(select(ProviderConfig).where(ProviderConfig.user_id == user_id))
        for item in existing_all.scalars().all():
            item.is_default = False

    result = await db.execute(
        select(ProviderConfig).where(
            ProviderConfig.user_id == user_id,
            ProviderConfig.provider == payload.provider,
        )
    )
    cfg = result.scalar_one_or_none()

    if not cfg:
        cfg = ProviderConfig(
            user_id=user_id,
            provider=payload.provider,
            model_name=payload.model_name.strip(),
            base_url=payload.base_url.strip(),
            is_default=payload.is_default,
        )
        db.add(cfg)
    else:
        cfg.model_name = payload.model_name.strip()
        cfg.base_url = payload.base_url.strip()
        cfg.is_default = payload.is_default

    if payload.api_key is not None and payload.api_key.strip():
        clean_key = payload.api_key.strip()
        cfg.encrypted_api_key = encrypt_secret(clean_key)
        cfg.key_hint = mask_api_key(clean_key)

    await db.commit()
    await db.refresh(cfg)

    settings = get_settings()
    env_key = settings.GEMINI_API_KEY if cfg.provider == "gemini" else settings.OPENAI_API_KEY
    return ProviderConfigResponse(
        provider=cfg.provider,
        model_name=cfg.model_name,
        has_api_key=bool(cfg.encrypted_api_key) or bool(env_key),
        key_hint=cfg.key_hint or (mask_api_key(env_key) if env_key else ""),
        base_url=cfg.base_url,
        is_default=cfg.is_default,
        using_server_env=not bool(cfg.encrypted_api_key) and bool(env_key),
        updated_at=cfg.updated_at,
    )


async def delete_provider_key(db: AsyncSession, user_id: str, provider: str) -> None:
    result = await db.execute(
        select(ProviderConfig).where(
            ProviderConfig.user_id == user_id,
            ProviderConfig.provider == provider,
        )
    )
    cfg = result.scalar_one_or_none()
    if cfg:
        cfg.encrypted_api_key = ""
        cfg.key_hint = ""
        await db.commit()


async def resolve_provider_credentials(
    db: AsyncSession,
    user_id: str,
    requested_provider: str | None = None,
    requested_model: str | None = None,
) -> tuple[str, str, str, str]:
    """Return (provider, model_name, decrypted_api_key, base_url)."""
    settings = get_settings()
    result = await db.execute(select(ProviderConfig).where(ProviderConfig.user_id == user_id))
    configs = list(result.scalars().all())
    by_provider = {c.provider: c for c in configs}

    provider = requested_provider
    if not provider:
        default_cfg = next((c for c in configs if c.is_default), None)
        provider = default_cfg.provider if default_cfg else settings.DEFAULT_LLM_PROVIDER

    cfg = by_provider.get(provider)
    model_name = requested_model or (cfg.model_name if cfg else None) or (
        settings.DEFAULT_LLM_MODEL
        if provider == settings.DEFAULT_LLM_PROVIDER
        else DEFAULT_MODELS.get(provider, "gpt-4o-mini")
    )

    api_key = ""
    if cfg and cfg.encrypted_api_key:
        api_key = decrypt_secret(cfg.encrypted_api_key)
    if not api_key:
        api_key = settings.GEMINI_API_KEY if provider == "gemini" else settings.OPENAI_API_KEY

    base_url = (cfg.base_url if cfg else "") or (settings.OPENAI_BASE_URL if provider == "openai" else "")
    return provider, model_name, api_key, base_url


async def get_usage_summary(db: AsyncSession, user_id: str) -> UsageSummaryResponse:
    exec_result = await db.execute(select(WorkflowExecution).where(WorkflowExecution.user_id == user_id))
    executions = list(exec_result.scalars().all())

    total_execs = len(executions)
    completed = sum(1 for e in executions if e.status == "completed")
    failed = sum(1 for e in executions if e.status == "failed")
    awaiting = sum(1 for e in executions if e.status == "awaiting_approval")
    durations = [e.duration_ms for e in executions if e.duration_ms is not None]
    avg_duration = round(sum(durations) / len(durations), 2) if durations else 0.0

    logs_result = await db.execute(
        select(UsageLog).where(UsageLog.user_id == user_id).order_by(UsageLog.created_at.asc())
    )
    logs = list(logs_result.scalars().all())

    prompt_tokens = sum(log.prompt_tokens for log in logs)
    completion_tokens = sum(log.completion_tokens for log in logs)
    total_tokens = prompt_tokens + completion_tokens
    total_cost = round(sum(log.cost_usd for log in logs), 6)

    agent_buckets: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"tokens": 0, "cost_usd": 0.0, "calls": 0}
    )
    daily_buckets: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"tokens": 0, "cost_usd": 0.0, "runs": 0}
    )

    for log in logs:
        bucket = agent_buckets[log.agent_role]
        bucket["tokens"] = int(bucket["tokens"]) + log.prompt_tokens + log.completion_tokens
        bucket["cost_usd"] = round(float(bucket["cost_usd"]) + log.cost_usd, 6)
        bucket["calls"] = int(bucket["calls"]) + 1

        day_key = log.created_at.strftime("%Y-%m-%d")
        d_bucket = daily_buckets[day_key]
        d_bucket["tokens"] = int(d_bucket["tokens"]) + log.prompt_tokens + log.completion_tokens
        d_bucket["cost_usd"] = round(float(d_bucket["cost_usd"]) + log.cost_usd, 6)

    for exc in executions:
        day_key = exc.started_at.strftime("%Y-%m-%d")
        daily_buckets[day_key]["runs"] = int(daily_buckets[day_key]["runs"]) + 1

    by_agent = [
        UsageByAgentItem(
            agent_role=role,
            tokens=int(vals["tokens"]),
            cost_usd=float(vals["cost_usd"]),
            calls=int(vals["calls"]),
        )
        for role, vals in sorted(agent_buckets.items())
    ]

    recent_daily = [
        {"date": day, **vals}
        for day, vals in sorted(daily_buckets.items())[-14:]
    ]

    return UsageSummaryResponse(
        total_executions=total_execs,
        completed_executions=completed,
        failed_executions=failed,
        awaiting_approval_executions=awaiting,
        total_tokens=total_tokens,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_cost_usd=total_cost,
        avg_duration_ms=avg_duration,
        by_agent=by_agent,
        recent_daily=recent_daily,
    )
