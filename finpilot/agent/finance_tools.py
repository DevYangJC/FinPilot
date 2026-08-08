"""财务部门对话工具 — 把账务核算与估值能力接入 ReAct 对话（"对话全能"）。

老板在对话里即可完成：记账、查科目余额、试算平衡、结账、估值分析。
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

from finpilot.services import accounting
from finpilot.services.valuation_service import calculate_dcf, valuation_to_dict

from .tool_registry import ToolContext, tool_registry


def _as_int(value: str | None) -> int | None:
    """user_id 兼容 str/None → int|None。"""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


@tool_registry.register(
    name="post_journal",
    description=(
        "记账：过账一笔复式记账凭证（借=贷）。lines 为分录列表，每行含 "
        "account_code(科目编码，如 1002=银行存款/6001=主营业务收入)、"
        "debit_amount 或 credit_amount。用于老板口述记账（如：收到货款 1000 元"
        " → 借银行存款 1000 / 贷主营业务收入 1000）。"
    ),
    parameters_schema={"lines": "list,必填,分录列表[{account_code, debit_amount?, credit_amount?}]", "description": "str,可选,凭证摘要"},
    tags=["accounting", "bookkeeping"],
)
def post_journal(ctx: ToolContext, **kwargs: Any) -> dict:
    lines_raw = kwargs.get("lines") or []
    description = kwargs.get("description") or ""
    if not lines_raw or ctx.db is None:
        return {"error": "缺少分录 lines 或数据库会话"}

    # 科目编码 → id 映射
    accounts = accounting.resolve_account_codes(ctx.db, ctx.tenant_id)
    lines: list[dict[str, Any]] = []
    for ln in lines_raw:
        code = ln.get("account_code")
        acct = accounts.get(code)
        if acct is None:
            return {"error": f"科目编码不存在：{code}（可用科目：{', '.join(sorted(accounts))}）"}
        lines.append({
            "account_id": acct.id,
            "debit_amount": float(ln.get("debit_amount") or 0.0),
            "credit_amount": float(ln.get("credit_amount") or 0.0),
            "description": ln.get("description"),
        })

    try:
        journal = accounting.create_journal(
            ctx.db, ctx.tenant_id, user_id=_as_int(ctx.user_id),
            entry_date=kwargs.get("entry_date") or _now(),
            lines=lines, description=description,
        )
    except ValueError as exc:
        return {"error": str(exc)}
    return {
        "journal_number": journal.journal_number,
        "total_debit": journal.total_debit,
        "total_credit": journal.total_credit,
        "note": "凭证已过账",
    }


@tool_registry.register(
    name="account_balances",
    description=(
        "科目余额：查询截至当前日期的各科目余额（借-贷），用于回答"
        "'现金还有多少''应收账款多少'等资金问题。"
    ),
    parameters_schema={},
    tags=["accounting", "query"],
)
def account_balances(ctx: ToolContext, **kwargs: Any) -> dict:
    if ctx.db is None:
        return {"error": "无数据库会话"}
    balances = accounting.account_balances(ctx.db, ctx.tenant_id)
    return {"balances": balances, "note": "balance=借-贷；资产/费用类余额为正，负债/权益/收入类为负"}


@tool_registry.register(
    name="trial_balance",
    description=(
        "试算平衡：按科目汇总借贷（可指定期间，缺省当前期间），"
        "用于'账平不平''试算一下'等问题。"
    ),
    parameters_schema={"period_id": "int,可选,会计期间 ID（不传则全量）"},
    tags=["accounting", "audit"],
)
def trial_balance(ctx: ToolContext, **kwargs: Any) -> dict:
    if ctx.db is None:
        return {"error": "无数据库会话"}
    period_id = kwargs.get("period_id")
    return accounting.trial_balance(ctx.db, ctx.tenant_id, int(period_id) if period_id else None)


@tool_registry.register(
    name="close_period",
    description=(
        "结账：校验试算平衡后关闭会计期间（此后该期间禁新增凭证）。"
        "用于'上季度的账结了吗'等场景的收尾动作。"
    ),
    parameters_schema={"period_id": "int,必填,会计期间 ID"},
    tags=["accounting", "admin"],
)
def close_period(ctx: ToolContext, **kwargs: Any) -> dict:
    if ctx.db is None:
        return {"error": "无数据库会话"}
    period_id = kwargs.get("period_id")
    if not period_id:
        return {"error": "缺少 period_id"}
    try:
        period = accounting.close_period(ctx.db, ctx.tenant_id, int(period_id), _as_int(ctx.user_id))
    except ValueError as exc:
        return {"error": str(exc)}
    return {"period": period.name, "status": period.status, "note": "期间已结账"}


@tool_registry.register(
    name="run_valuation",
    description=(
        "估值分析：DCF 折现现金流模型，输入未来自由现金流/折现率等，"
        "返回企业价值与股权价值。用于'这家公司值多少''估值分析'等问题。"
    ),
    parameters_schema={
        "free_cash_flows": "list,必填,未来自由现金流序列",
        "wacc": "float,必填,加权平均资本成本(如 0.10)",
        "terminal_growth_rate": "float,可选,永续增长率(默认 0.03)",
        "shares_outstanding": "float,可选,流通股数(用于每股价值)",
        "total_debt": "float,可选,总负债",
        "cash_and_equivalents": "float,可选,现金及等价物",
    },
    tags=["valuation", "analysis"],
)
def run_valuation(ctx: ToolContext, **kwargs: Any) -> dict:
    flows = kwargs.get("free_cash_flows")
    wacc = kwargs.get("wacc")
    if not flows or wacc is None:
        return {"error": "缺少 free_cash_flows 或 wacc"}
    try:
        result = calculate_dcf(
            free_cash_flows=[float(f) for f in flows],
            wacc=float(wacc),
            terminal_growth_rate=float(kwargs.get("terminal_growth_rate") or 0.03),
            shares_outstanding=float(kwargs["shares_outstanding"]) if kwargs.get("shares_outstanding") else None,
            total_debt=float(kwargs.get("total_debt") or 0),
            cash_and_equivalents=float(kwargs.get("cash_and_equivalents") or 0),
        )
    except (TypeError, ValueError) as exc:
        return {"error": f"估值参数错误：{exc}"}
    return valuation_to_dict(result)


@tool_registry.register(
    name="run_finance_department",
    description=(
        "财务部门编排：把涉及多个职能的财务任务交给虚拟财务部门（CFO 协调），"
        "自动路由到核算/分析/文档/风控等职能执行并汇总汇报。"
        "适用于跨职能任务（如'这个月现金够发工资吗'='资金余额+工资计提+分析'、"
        "'查一下异常大额支出'='风控+分析'）。单一职能的简单问题直接用对应工具即可。"
    ),
    parameters_schema={
        "task": "str,必填,老板的任务描述",
        "use_crew": "bool,可选,是否启用 CrewAI 编排（默认 true，失败自动降级规则路由）",
    },
    tags=["department", "orchestration"],
)
def run_finance_department(ctx: ToolContext, **kwargs: Any) -> dict:
    from finpilot.services.finance_department import orchestrate_department

    task = kwargs.get("task") or ""
    if not task:
        return {"error": "缺少参数: task"}
    if ctx.db is None:
        return {"error": "无数据库会话"}
    result = orchestrate_department(
        ctx.db, ctx.tenant_id, ctx.user_id, task,
        use_crew=bool(kwargs.get("use_crew", True)),
    )
    return result
