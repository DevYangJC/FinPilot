"""部门工作台 API — 虚拟财务部门概览（角色/能力/账务状态）。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from finpilot.agent import tool_registry
from finpilot.database.models import AccountingPeriod, PostingJournal
from finpilot.services.finance_department import DEPARTMENT_ROLES

from .deps import get_current_user, get_db_session, tenant_of

router = APIRouter(prefix="/department", tags=["department"])


def _ok(data: Any, message: str = "ok") -> dict[str, Any]:
    return {"code": 0, "message": message, "data": data}


@router.get("/overview")
def department_overview(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """部门概览：职能角色 / 可用工具 / 期间状态 / 最近凭证。"""
    tenant_id = tenant_of(current_user)

    roles = []
    for key, role_def in DEPARTMENT_ROLES.items():
        tools = []
        for t in role_def["tools"]:
            spec = tool_registry.get(t)
            if spec is not None:
                tools.append({"name": spec.name, "description": spec.description})
        roles.append({"key": key, "role": role_def["role"], "goal": role_def["goal"], "tools": tools})

    periods = (
        db.query(AccountingPeriod)
        .filter(AccountingPeriod.tenant_id == tenant_id)
        .order_by(AccountingPeriod.start_date.desc())
        .limit(6)
        .all()
    )
    journal_count = (
        db.query(func.count(PostingJournal.id))
        .filter(PostingJournal.tenant_id == tenant_id)
        .scalar()
        or 0
    )
    recent_journals = (
        db.query(PostingJournal)
        .filter(PostingJournal.tenant_id == tenant_id)
        .order_by(PostingJournal.entry_date.desc(), PostingJournal.id.desc())
        .limit(5)
        .all()
    )
    return _ok({
        "roles": roles,
        "periods": [
            {"id": p.id, "name": p.name, "status": p.status} for p in periods
        ],
        "journal_count": journal_count,
        "recent_journals": [
            {
                "journal_number": j.journal_number,
                "entry_date": j.entry_date.isoformat(),
                "description": j.description or "",
                "total_debit": j.total_debit,
            }
            for j in recent_journals
        ],
    })
