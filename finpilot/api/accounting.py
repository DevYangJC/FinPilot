"""账务 API — 虚拟财务部门核算层（凭证过账 / 期间结账 / 总账 / 试算平衡）。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from finpilot.database.models import AccountingPeriod
from finpilot.services import accounting

from .deps import get_current_user, get_db_session, require_admin, tenant_of

router = APIRouter(prefix="/accounting", tags=["accounting"])


class JournalLine(BaseModel):
    """凭证分录行：借/贷二选一（复式记账）。"""

    account_id: int
    debit_amount: float = 0.0
    credit_amount: float = 0.0
    description: str | None = None


class JournalCreate(BaseModel):
    entry_date: datetime
    lines: list[JournalLine]
    description: str = ""


def _ok(data: Any, message: str = "ok") -> dict[str, Any]:
    return {"code": 0, "message": message, "data": data}


@router.post("/journals", status_code=status.HTTP_201_CREATED)
def post_journal(
    req: JournalCreate,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """过账一笔凭证：校验期间开放、借贷平衡、科目有效。"""
    tenant_id = tenant_of(current_user)
    try:
        journal = accounting.create_journal(
            db,
            tenant_id,
            user_id=current_user.get("user_id"),
            entry_date=req.entry_date,
            lines=[ln.model_dump() for ln in req.lines],
            description=req.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _ok({
        "journal_number": journal.journal_number,
        "id": journal.id,
        "period_id": journal.period_id,
        "total_debit": journal.total_debit,
        "total_credit": journal.total_credit,
    }, "凭证已过账")


@router.get("/trial-balance")
def get_trial_balance(
    period_id: int | None = Query(default=None),
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """试算平衡：按科目汇总借贷余额。"""
    tenant_id = tenant_of(current_user)
    return _ok(accounting.trial_balance(db, tenant_id, period_id))


@router.get("/ledger")
def get_ledger(
    period_id: int,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """总账明细：期间内全部分录。"""
    tenant_id = tenant_of(current_user)
    return _ok(accounting.general_ledger(db, tenant_id, period_id))


@router.get("/balances")
def get_balances(
    as_of: datetime | None = Query(default=None),
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """截至日期的科目余额（资金/报表 Agent 用）。"""
    tenant_id = tenant_of(current_user)
    return _ok(accounting.account_balances(db, tenant_id, as_of))


@router.get("/periods")
def list_periods(
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """会计期间列表。"""
    tenant_id = tenant_of(current_user)
    rows = (
        db.query(AccountingPeriod)
        .filter(AccountingPeriod.tenant_id == tenant_id)
        .order_by(AccountingPeriod.start_date.desc())
        .all()
    )
    return _ok([
        {
            "id": p.id,
            "name": p.name,
            "start_date": p.start_date.isoformat(),
            "end_date": p.end_date.isoformat(),
            "status": p.status,
        }
        for p in rows
    ])


@router.post("/periods/{period_id}/close")
def close_period(
    period_id: int,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    """结账：试算平衡校验通过后关闭期间。"""
    tenant_id = tenant_of(current_user)
    try:
        period = accounting.close_period(db, tenant_id, period_id, current_user.get("user_id"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _ok({"id": period.id, "name": period.name, "status": period.status}, "期间已结账")


@router.post("/periods/{period_id}/reopen")
def reopen_period(
    period_id: int,
    db: Session = Depends(get_db_session),
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    """反结账（审计留痕场景使用）。"""
    tenant_id = tenant_of(current_user)
    try:
        period = accounting.reopen_period(db, tenant_id, period_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _ok({"id": period.id, "name": period.name, "status": period.status}, "期间已反结账")
