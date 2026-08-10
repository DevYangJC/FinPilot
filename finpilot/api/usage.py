# -*- coding: utf-8 -*-
"""LLM 用量与成本看板路由（扩展能力：用量/成本治理）。

端点（统一前缀 /usage）：
- GET  /summary      用量汇总（总量/成本/按模型分布/按日趋势）
- GET  /pricing      查看当前单价表（默认 + 生效）
- PUT  /pricing      管理员覆盖单价（``model:in,out;model:in,out``）
- GET  /budget       本月花费与预算对比（预算来自系统设置 llm_budget_monthly）

数据来自 ``llm_usage_logs`` 表，由 ``llm.client`` 在每次 LLM 调用后写入。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from finpilot.api.deps import get_current_user, get_db_session, require_admin, tenant_of
from finpilot.services.llm_usage import current_pricing, usage_summary

router = APIRouter(prefix="/usage", tags=["LLM Usage"])


@router.get("/summary")
def get_usage_summary(
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """用量汇总：最近 N 天调用量、成本、按模型分布、按日趋势。"""
    return {"code": 0, "message": "ok", "data": usage_summary(db, tenant_of(current_user), days)}


@router.get("/pricing")
def get_pricing(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """查看当前单价表（默认 + 生效值）。"""
    return {"code": 0, "message": "ok", "data": current_pricing(db)}


@router.put("/pricing")
def set_pricing(
    payload: dict,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    """覆盖模型单价（管理员）。格式：``gpt-4o:0.0165,0.066;deepseek-chat:0.001,0.002``。"""
    raw = (payload.get("pricing") or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="pricing 不能为空")
    # 简单校验格式
    for seg in raw.split(";"):
        seg = seg.strip()
        if not seg or ":" not in seg:
            continue
        name, _, rates = seg.partition(":")
        parts = rates.split(",")
        if len(parts) != 2:
            raise HTTPException(status_code=400, detail=f"单价格式错误: {seg}")
        try:
            float(parts[0]), float(parts[1])
        except ValueError:
            raise HTTPException(status_code=400, detail=f"单价非数字: {seg}")

    from finpilot.services.settings_reader import set_setting

    set_setting(db, "llm_cost_per_1k", raw, "default")
    return {"code": 0, "message": "ok", "data": current_pricing(db)}


@router.get("/budget")
def get_budget(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """本月花费与预算对比（预算来自系统设置 llm_budget_monthly，元）。"""
    from datetime import datetime, timezone

    from finpilot.database.models import LLMUsageLog
    from finpilot.services.settings_reader import get_setting

    from sqlalchemy import func

    tenant_id = tenant_of(current_user)
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    spent = (
        db.query(func.coalesce(func.sum(LLMUsageLog.cost), 0.0))
        .filter(LLMUsageLog.tenant_id == tenant_id, LLMUsageLog.created_at >= month_start)
        .scalar()
        or 0.0
    )
    budget = float(get_setting(db, "llm_budget_monthly", 0, tenant_id) or 0)
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "month": now.strftime("%Y-%m"),
            "spent": round(float(spent), 4),
            "budget": budget,
            "remaining": round(budget - float(spent), 4) if budget else None,
            "percent_used": round(float(spent) / budget * 100, 1) if budget else None,
        },
    }
