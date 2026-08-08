"""资金服务 — 现金头寸 / 应收应付 / 现金流预测（虚拟财务部门资金专员）。

数据来源：账务科目余额（银行存款/应收账款/应付账款）+ 发票台账（到期应收应付）。
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

from sqlalchemy.orm import Session

from finpilot.database.models import Invoice

from .accounting import account_balances


def _balance_by_code(balances: list[dict[str, Any]], code: str) -> float:
    for b in balances:
        if b["code"] == code:
            return float(b["balance"])
    return 0.0


def cash_position(db: Session, tenant_id: str) -> dict[str, Any]:
    """现金头寸：银行存款 + 应收未收 - 应付未付。"""
    balances = account_balances(db, tenant_id)
    bank = _balance_by_code(balances, "1002")   # 银行存款（资产，正=有）
    ar = _balance_by_code(balances, "1122")     # 应收账款（资产）
    ap = _balance_by_code(balances, "2202")     # 应付账款（负债，余额为负）
    return {
        "bank_balance": round(bank, 2),
        "receivables": round(ar, 2),
        "payables": round(-ap, 2),
        "net_position": round(bank + ar + ap, 2),
        "note": "net_position = 银行存款 + 应收账款 - 应付账款",
    }


def _invoice_totals(db: Session, tenant_id: str, invoice_type: str) -> list[dict[str, Any]]:
    rows = (
        db.query(Invoice)
        .filter(
            Invoice.tenant_id == tenant_id,
            Invoice.invoice_type == invoice_type,
            Invoice.status.in_(["pending", "overdue"]),
        )
        .all()
    )
    return [
        {
            "number": i.invoice_number,
            "vendor": i.vendor or "",
            "amount": round(float(i.total_amount or 0.0), 2),
            "due_date": i.due_date.isoformat() if i.due_date else None,
            "status": i.status,
        }
        for i in rows
    ]


def cash_forecast(db: Session, tenant_id: str, days: int = 30) -> dict[str, Any]:
    """现金流预测：未来 N 天应收到期/应付到期 + 现金头寸。"""
    today = _dt.date.today()
    horizon = today + _dt.timedelta(days=max(days, 1))
    incoming = 0.0
    outgoing = 0.0
    for inv in _invoice_totals(db, tenant_id, "receivable"):
        if inv["due_date"] and inv["due_date"] <= horizon.isoformat():
            incoming += inv["amount"]
    for inv in _invoice_totals(db, tenant_id, "payable"):
        if inv["due_date"] and inv["due_date"] <= horizon.isoformat():
            outgoing += inv["amount"]

    pos = cash_position(db, tenant_id)
    projected = pos["net_position"] + incoming - outgoing
    return {
        "horizon_days": days,
        "incoming_receivables": round(incoming, 2),
        "outgoing_payables": round(outgoing, 2),
        "net_position_today": pos["net_position"],
        "projected_position": round(projected, 2),
        "warning": projected < 0,
        "note": "projected = 当前净头寸 + 期内应收 - 期内应付（不含工资等固定支出）",
    }
