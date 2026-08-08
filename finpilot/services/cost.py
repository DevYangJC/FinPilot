"""成本核算服务 — 费用科目归集与预算对比（虚拟财务部门管理会计）。

数据来源：账务分录（按费用科目汇总）+ 预算表（budgets 表，若有）。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from finpilot.database.models import Account, JournalEntry

# 费用类科目（category=费用）默认口径
_EXPENSE_CATEGORY = "费用"


def cost_summary(db: Session, tenant_id: str, period_id: int | None = None) -> dict[str, Any]:
    """按费用科目汇总借方发生额（成本/费用归集）。"""
    q = (
        db.query(
            Account.code,
            Account.name,
            func.coalesce(func.sum(JournalEntry.debit_amount), 0.0),
        )
        .join(JournalEntry, JournalEntry.account_id == Account.id)
        .filter(
            JournalEntry.tenant_id == tenant_id,
            Account.category == _EXPENSE_CATEGORY,
        )
    )
    if period_id is not None:
        q = q.filter(JournalEntry.period_id == period_id)
    rows = q.group_by(Account.id, Account.code, Account.name).all()

    items = [
        {"code": code, "name": name, "amount": round(float(amount), 2)}
        for code, name, amount in rows
        if amount
    ]
    return {
        "period_id": period_id,
        "items": items,
        "total_expense": round(sum(i["amount"] for i in items), 2),
    }
