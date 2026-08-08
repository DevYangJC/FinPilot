"""账务服务 — 记账凭证 / 会计期间 / 总账 / 试算平衡（虚拟财务部门核算层）。

模型参考 Tryton account 模块（period / move / move.line），
与现有 journal_entries 表兼容：新分录挂在凭证头 + 期间下，历史裸分录不受影响。
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from finpilot.database.models import Account, AccountingPeriod, JournalEntry, PostingJournal

# 标准科目表（简化企业会计准则，按类别分组；category 与现有 Account 一致）
DEFAULT_ACCOUNTS: list[tuple[str, str, str]] = [
    # (code, name, category)
    ("1001", "库存现金", "资产"),
    ("1002", "银行存款", "资产"),
    ("1122", "应收账款", "资产"),
    ("1405", "库存商品", "资产"),
    ("1601", "固定资产", "资产"),
    ("2001", "短期借款", "负债"),
    ("2202", "应付账款", "负债"),
    ("2211", "应付职工薪酬", "负债"),
    ("2221", "应交税费", "负债"),
    ("4001", "实收资本", "权益"),
    ("4103", "本年利润", "权益"),
    ("4104", "利润分配", "权益"),
    ("6001", "主营业务收入", "收入"),
    ("6401", "主营业务成本", "费用"),
    ("6601", "销售费用", "费用"),
    ("6602", "管理费用", "费用"),
    ("6603", "财务费用", "费用"),
]


def seed_default_accounts(db: Session, tenant_id: str) -> int:
    """播种标准科目表（仅首次）；返回新建科目数。"""
    existing = db.query(Account).filter(Account.tenant_id == tenant_id).count()
    if existing > 0:
        return 0
    for code, name, category in DEFAULT_ACCOUNTS:
        db.add(Account(tenant_id=tenant_id, code=code, name=name, category=category, is_active=True))
    db.commit()
    return len(DEFAULT_ACCOUNTS)


def resolve_account_codes(db: Session, tenant_id: str) -> dict[str, Account]:
    """租户科目编码 → Account 映射（对话工具用）。"""
    rows = (
        db.query(Account)
        .filter(Account.tenant_id == tenant_id, Account.is_active.is_(True))
        .all()
    )
    return {a.code: a for a in rows}


def _period_name(d: _dt.date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def get_or_create_period(db: Session, tenant_id: str, entry_date: _dt.datetime) -> AccountingPeriod:
    """取日期所在会计期间，不存在则创建（开放）。"""
    name = _period_name(entry_date.date())
    period = (
        db.query(AccountingPeriod)
        .filter(AccountingPeriod.tenant_id == tenant_id, AccountingPeriod.name == name)
        .first()
    )
    if period is not None:
        return period
    start = entry_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1, day=1) - _dt.timedelta(seconds=1)
    else:
        end = start.replace(month=start.month + 1, day=1) - _dt.timedelta(seconds=1)
    period = AccountingPeriod(
        tenant_id=tenant_id, name=name, start_date=start, end_date=end, status="open"
    )
    db.add(period)
    db.commit()
    db.refresh(period)
    return period


def _next_journal_number(db: Session, tenant_id: str, period_name: str) -> str:
    """生成期间内自增凭证号：JZ-2026-08-0001。"""
    prefix = f"JZ-{period_name}"
    last = (
        db.query(PostingJournal)
        .filter(
            PostingJournal.tenant_id == tenant_id,
            PostingJournal.journal_number.like(prefix + "%"),
        )
        .order_by(PostingJournal.journal_number.desc())
        .first()
    )
    seq = 1
    if last is not None and last.journal_number:
        try:
            seq = int(last.journal_number.rsplit("-", 1)[-1]) + 1
        except ValueError:
            seq = 1
    return f"{prefix}-{seq:04d}"


def create_journal(
    db: Session,
    tenant_id: str,
    user_id: int | None,
    entry_date: _dt.datetime,
    lines: list[dict[str, Any]],
    description: str = "",
) -> PostingJournal:
    """过账一笔凭证：校验期间开放 / 借贷平衡 / 科目有效 / 金额为正，写入凭证头+分录。"""
    if not lines or len(lines) < 2:
        raise ValueError("凭证至少需要两行分录（借贷方）")

    period = get_or_create_period(db, tenant_id, entry_date)
    if period.status != "open":
        raise ValueError(f"会计期间 {period.name} 已结账，禁止新增凭证")

    total_debit = 0.0
    total_credit = 0.0
    prepared: list[dict[str, Any]] = []
    for ln in lines:
        account_id = ln.get("account_id")
        debit = float(ln.get("debit_amount") or 0.0)
        credit = float(ln.get("credit_amount") or 0.0)
        if account_id is None:
            raise ValueError("分录缺少科目 account_id")
        if debit < 0 or credit < 0:
            raise ValueError("借贷金额不能为负")
        if debit == 0 and credit == 0:
            raise ValueError("分录金额不能为 0")
        if debit > 0 and credit > 0:
            raise ValueError("单行分录不能同时有借和贷")
        acct = db.get(Account, account_id)
        if acct is None or not acct.is_active:
            raise ValueError(f"科目 {account_id} 不存在或已停用")
        total_debit += debit
        total_credit += credit
        prepared.append({
            "account_id": account_id,
            "description": ln.get("description"),
            "debit_amount": debit,
            "credit_amount": credit,
        })

    if abs(total_debit - total_credit) > 1e-6:
        raise ValueError(
            f"借贷不平衡：借方 {total_debit:.2f} ≠ 贷方 {total_credit:.2f}"
        )

    journal = PostingJournal(
        tenant_id=tenant_id,
        journal_number=_next_journal_number(db, tenant_id, period.name),
        period_id=period.id,
        entry_date=entry_date,
        description=description,
        status="posted",
        total_debit=total_debit,
        total_credit=total_credit,
        posted_at=_dt.datetime.now(_dt.timezone.utc),
        posted_by=user_id,
        created_by=user_id,
    )
    db.add(journal)
    db.flush()

    for p in prepared:
        db.add(JournalEntry(
            tenant_id=tenant_id,
            entry_date=entry_date,
            account_id=p["account_id"],
            journal_id=journal.id,
            period_id=period.id,
            description=p["description"],
            debit_amount=p["debit_amount"],
            credit_amount=p["credit_amount"],
            reference=journal.journal_number,
            created_by=user_id,
        ))
    db.commit()
    db.refresh(journal)
    return journal


def close_period(db: Session, tenant_id: str, period_id: int, user_id: int | None) -> AccountingPeriod:
    """结账：校验试算平衡后关闭期间（此后禁新增凭证）。"""
    period = db.get(AccountingPeriod, period_id)
    if period is None or period.tenant_id != tenant_id:
        raise ValueError("期间不存在")
    if period.status == "closed":
        return period
    tb = trial_balance(db, tenant_id, period_id)
    if abs(tb["total_debit"] - tb["total_credit"]) > 1e-6:
        raise ValueError("试算不平衡，无法结账")
    period.status = "closed"
    period.closed_at = _dt.datetime.now(_dt.timezone.utc)
    period.closed_by = user_id
    db.commit()
    db.refresh(period)
    return period


def reopen_period(db: Session, tenant_id: str, period_id: int) -> AccountingPeriod:
    """反结账（需审计留痕场景才用）。"""
    period = db.get(AccountingPeriod, period_id)
    if period is None or period.tenant_id != tenant_id:
        raise ValueError("期间不存在")
    period.status = "open"
    period.closed_at = None
    period.closed_by = None
    db.commit()
    db.refresh(period)
    return period


def trial_balance(db: Session, tenant_id: str, period_id: int | None = None) -> dict[str, Any]:
    """试算平衡：按科目汇总借贷与余额（期间内；period_id 为空则全量）。"""
    q = (
        db.query(
            Account.code,
            Account.name,
            Account.category,
            func.coalesce(func.sum(JournalEntry.debit_amount), 0.0),
            func.coalesce(func.sum(JournalEntry.credit_amount), 0.0),
        )
        .join(JournalEntry, JournalEntry.account_id == Account.id)
        .filter(JournalEntry.tenant_id == tenant_id)
    )
    if period_id is not None:
        q = q.filter(JournalEntry.period_id == period_id)
    rows = q.group_by(Account.id, Account.code, Account.name, Account.category).all()

    lines: list[dict[str, Any]] = []
    total_debit = 0.0
    total_credit = 0.0
    for code, name, category, debit, credit in rows:
        d = float(debit or 0.0)
        c = float(credit or 0.0)
        total_debit += d
        total_credit += c
        lines.append({
            "code": code,
            "name": name,
            "category": category,
            "debit": round(d, 2),
            "credit": round(c, 2),
            "balance": round(d - c, 2),
        })
    return {
        "lines": lines,
        "total_debit": round(total_debit, 2),
        "total_credit": round(total_credit, 2),
        "balanced": abs(total_debit - total_credit) <= 1e-6,
    }


def general_ledger(db: Session, tenant_id: str, period_id: int) -> list[dict[str, Any]]:
    """总账明细：期间内全部分录，按日期排序。"""
    rows = (
        db.query(JournalEntry, Account.code, Account.name)
        .join(Account, JournalEntry.account_id == Account.id)
        .filter(JournalEntry.tenant_id == tenant_id, JournalEntry.period_id == period_id)
        .order_by(JournalEntry.entry_date, JournalEntry.id)
        .all()
    )
    return [
        {
            "journal_number": je.reference or "",
            "entry_date": je.entry_date.isoformat(),
            "code": code,
            "account": name,
            "description": je.description or "",
            "debit": round(je.debit_amount, 2),
            "credit": round(je.credit_amount, 2),
        }
        for je, code, name in rows
    ]


def account_balances(
    db: Session, tenant_id: str, as_of: _dt.datetime | None = None
) -> list[dict[str, Any]]:
    """截至日期的科目余额（用于资金/报表 Agent）。"""
    q = (
        db.query(
            Account.code,
            Account.name,
            Account.category,
            func.coalesce(func.sum(JournalEntry.debit_amount), 0.0),
            func.coalesce(func.sum(JournalEntry.credit_amount), 0.0),
        )
        .join(JournalEntry, JournalEntry.account_id == Account.id)
        .filter(JournalEntry.tenant_id == tenant_id)
    )
    if as_of is not None:
        q = q.filter(JournalEntry.entry_date <= as_of)
    rows = q.group_by(Account.id, Account.code, Account.name, Account.category).all()
    return [
        {
            "code": code,
            "name": name,
            "category": category,
            "balance": round(float(debit or 0.0) - float(credit or 0.0), 2),
        }
        for code, name, category, debit, credit in rows
    ]

