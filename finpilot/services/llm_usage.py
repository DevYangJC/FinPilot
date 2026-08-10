# -*- coding: utf-8 -*-
"""LLM 用量与成本核算服务 — 记录每次调用、按模型单价估算成本、汇总看板。

设计要点：
- ``record_usage`` 由 ``llm.client`` 在每次 LLM 调用后 best-effort 调用（集中捕获）。
- 单价以「每 1K token 的元/人民币」表示，默认内置常见模型；可用
  ``llm_cost_per_1k_in/out`` 系统设置覆盖（管理后台可调）。
- 汇总接口供前端用量/成本看板消费。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from finpilot.database.models import LLMUsageLog

logger = logging.getLogger(__name__)

# 内置默认单价（每 1K token，元）：键为模型名（支持 * 通配匹配），值为 (输入, 输出)
_DEFAULT_PRICING: dict[str, tuple[float, float]] = {
    "gpt-4o": (0.0165, 0.066),
    "gpt-4o-mini": (0.0011, 0.0044),
    "gpt-4.1": (0.015, 0.06),
    "o1": (0.0875, 0.35),
    "o3-mini": (0.0077, 0.0309),
    "claude-3-5-sonnet": (0.022, 0.11),
    "claude-3-7-sonnet": (0.022, 0.11),
    "claude-3-haiku": (0.0025, 0.0125),
    "deepseek-chat": (0.001, 0.002),
    "deepseek-reasoner": (0.002, 0.008),
    "qwen-plus": (0.002, 0.006),
    "qwen-max": (0.008, 0.02),
    "glm-4": (0.001, 0.001),
    # 本地/开源模型：按显存与折算，给一个保守估算
    "ollama": (0.0005, 0.0005),
    "llama": (0.0005, 0.0005),
    "qwen2.5": (0.0005, 0.0005),
    # 兜底
    "*": (0.002, 0.008),
}


def _resolve_price(model: str, pricing: dict[str, tuple[float, float]] | None) -> tuple[float, float]:
    """按模型名解析单价；先精确匹配，再按前缀/通配，最后兜底。"""
    table = pricing or _DEFAULT_PRICING
    m = (model or "").lower()
    if m in table:
        return table[m]
    # 前缀匹配（如 gpt-4o-2024-08 → gpt-4o）
    for key, price in table.items():
        if key != "*" and m.startswith(key):
            return price
    return table.get("*", (0.002, 0.008))


def _load_overrides(db: Session | None) -> dict[str, tuple[float, float]] | None:
    """从系统设置读取用户覆盖单价（格式 ``model:in,out;model:in,out``）。"""
    if db is None:
        return None
    try:
        from finpilot.services.settings_reader import get_setting

        raw = get_setting(db, "llm_cost_per_1k", "", "default") or ""
    except Exception:  # noqa: BLE001
        return None
    if not raw or not raw.strip():
        return None
    overrides: dict[str, tuple[float, float]] = {}
    for seg in raw.split(";"):
        seg = seg.strip()
        if not seg or ":" not in seg:
            continue
        name, _, rates = seg.partition(":")
        try:
            cin, cout = (float(x) for x in rates.split(","))
            overrides[name.strip()] = (cin, cout)
        except (TypeError, ValueError):
            continue
    return overrides or None


def estimate_cost(model: str, tokens_in: int, tokens_out: int, db: Session | None = None) -> float:
    """按单价估算一次调用成本（元），精度保留 4 位。"""
    overrides = _load_overrides(db)
    cin, cout = _resolve_price(model, overrides)
    cost = (tokens_in or 0) / 1000 * cin + (tokens_out or 0) / 1000 * cout
    return round(cost, 4)


def record_usage(
    db: Session,
    *,
    tenant_id: str | None,
    user_id: str | None,
    provider: str,
    model: str,
    tokens_in: int,
    tokens_out: int,
) -> LLMUsageLog | None:
    """记录一次 LLM 调用用量（含估算成本）。返回记录或 None（失败）。"""
    try:
        row = LLMUsageLog(
            tenant_id=tenant_id or "default",
            user_id=user_id,
            provider=provider or "openai",
            model=model or "unknown",
            tokens_in=tokens_in or 0,
            tokens_out=tokens_out or 0,
            cost=estimate_cost(model, tokens_in, tokens_out, db),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row
    except Exception as exc:  # noqa: BLE001  用量记录失败不应影响主流程
        logger.warning("record_llm_usage_failed: %s", exc)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return None


def usage_summary(db: Session, tenant_id: str, days: int = 7) -> dict[str, Any]:
    """汇总最近 N 天用量：总量、成本、按模型分布、按日趋势。"""
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(days, 1))
    base = db.query(LLMUsageLog).filter(LLMUsageLog.tenant_id == tenant_id)

    total_in = base.with_entities(func.coalesce(func.sum(LLMUsageLog.tokens_in), 0)).scalar() or 0
    total_out = base.with_entities(func.coalesce(func.sum(LLMUsageLog.tokens_out), 0)).scalar() or 0
    total_cost = base.with_entities(func.coalesce(func.sum(LLMUsageLog.cost), 0.0)).scalar() or 0.0
    calls = base.count()

    # 按模型分组（全期）
    by_model = base.with_entities(
        LLMUsageLog.model,
        func.count(LLMUsageLog.id),
        func.coalesce(func.sum(LLMUsageLog.tokens_in), 0),
        func.coalesce(func.sum(LLMUsageLog.tokens_out), 0),
        func.coalesce(func.sum(LLMUsageLog.cost), 0.0),
    ).group_by(LLMUsageLog.model).all()
    model_rows = [
        {
            "model": m,
            "calls": c,
            "tokens_in": int(ti),
            "tokens_out": int(to),
            "cost": round(float(cost), 4),
        }
        for m, c, ti, to, cost in by_model
    ]

    # 按日趋势（近 N 天，含 0）
    recent = base.filter(LLMUsageLog.created_at >= cutoff)
    by_day = recent.with_entities(
        func.date(LLMUsageLog.created_at),
        func.count(LLMUsageLog.id),
        func.coalesce(func.sum(LLMUsageLog.tokens_in), 0),
        func.coalesce(func.sum(LLMUsageLog.tokens_out), 0),
        func.coalesce(func.sum(LLMUsageLog.cost), 0.0),
    ).group_by(func.date(LLMUsageLog.created_at)).all()
    day_map = {str(d): (c, int(ti), int(to), round(float(cost), 4)) for d, c, ti, to, cost in by_day}
    trend: list[dict[str, Any]] = []
    for i in range(days, 0, -1):
        d = (datetime.now(timezone.utc) - timedelta(days=i)).strftime("%Y-%m-%d")
        c, ti, to, cost = day_map.get(d, (0, 0, 0, 0.0))
        trend.append({"date": d, "calls": c, "tokens_in": ti, "tokens_out": to, "cost": cost})

    model_rows.sort(key=lambda x: x["cost"], reverse=True)
    return {
        "days": days,
        "calls": calls,
        "tokens_in": int(total_in),
        "tokens_out": int(total_out),
        "total_tokens": int(total_in) + int(total_out),
        "total_cost": round(float(total_cost), 4),
        "by_model": model_rows,
        "trend": trend,
    }


def current_pricing(db: Session | None = None) -> dict[str, Any]:
    """返回当前生效的单价表（默认 + 用户覆盖）。"""
    overrides = _load_overrides(db)
    merged = dict(_DEFAULT_PRICING)
    if overrides:
        merged.update(overrides)
    return {
        "default": {k: {"in_per_1k": v[0], "out_per_1k": v[1]} for k, v in _DEFAULT_PRICING.items()},
        "effective": {k: {"in_per_1k": v[0], "out_per_1k": v[1]} for k, v in merged.items()},
    }
