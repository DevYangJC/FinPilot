"""财务部门编排 — 虚拟 CFO 带领职能 Agent 完成老板任务（阶段 C）。

双层设计（兼顾能力与可测性）：
1. CrewAI 层：CFO(manager) + 职能 Agents（核算/分析/文档/风险），hierarchical 编排，
   LLM 可用时自动拆解任务、委派、汇总；
2. 规则路由层：LLM 不可用/超时时的确定性兜底——关键词路由到职能 Agent，
   逐个执行并汇总。两条路径共用同一组职能工具（tool_registry）。

对话接入：ReAct LLM 理解老板意图 → 调 run_finance_department 工具 →
本服务路由到部门职能 → 结构化汇报。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from finpilot.agent.tool_registry import tool_registry
from finpilot.llm.config import get_default_config

# 职能 Agent 定义：名称 → (角色说明, 工具名列表, 工作描述)
DEPARTMENT_ROLES: dict[str, dict[str, Any]] = {
    "accounting": {
        "role": "核算会计",
        "goal": "负责记账、科目余额、试算平衡与期间结账",
        "tools": ["post_journal", "account_balances", "trial_balance", "close_period"],
    },
    "analyst": {
        "role": "财务分析师",
        "goal": "负责财务数据查询与估值分析",
        "tools": ["nl2sql", "run_valuation"],
    },
    "document": {
        "role": "文档专员",
        "goal": "负责财务文档问答与解析",
        "tools": ["document_qa", "parse_document"],
    },
    "risk": {
        "role": "风控专员",
        "goal": "负责财务风险识别与异常提示",
        "tools": ["assess_risk"],
    },
    "tax": {
        "role": "税务专员",
        "goal": "负责增值税/附加税/企业所得税测算",
        "tools": ["run_tax_calculation"],
    },
    "treasury": {
        "role": "资金专员",
        "goal": "负责现金头寸与现金流预测",
        "tools": ["run_cash_analysis"],
    },
    "cost": {
        "role": "管理会计",
        "goal": "负责费用归集与成本分析",
        "tools": ["run_cost_analysis"],
    },
    "data": {
        "role": "数据专员",
        "goal": "负责行情查询与凭证智能录入",
        "tools": ["market_quote", "record_voucher_text"],
    },
}

# 规则路由：任务关键词 → 需要执行的职能（按顺序）
_ROUTE_RULES: list[tuple[tuple[str, ...], list[str]]] = [
    (("记账", "入账", "凭证", "过账", "记一笔"), ["accounting"]),
    (("试算", "账平", "平不平"), ["accounting"]),
    (("结账", "关账"), ["accounting"]),
    (("余额", "现金", "银行存款", "应收", "应付", "账上有多少", "资金"), ["accounting", "analyst"]),
    (("估值", "值多少", "值多少钱", "合理估值", "折现"), ["analyst"]),
    (("风险", "异常", "大额", "危险", "可疑"), ["risk", "analyst"]),
    (("文档", "报告", "上传", "PDF", "Excel", "excel", "pdf"), ["document"]),
    (("税", "增值税", "所得税", "附加税", "税负"), ["tax"]),
    (("现金流", "现金预测", "资金预测", "够不够"), ["treasury", "accounting"]),
    (("费用", "成本", "花了多少", "开销"), ["cost"]),
    (("行情", "股价", "今天涨", "股票"), ["data"]),
    (("查", "多少", "趋势", "同比", "环比", "报表", "收入", "利润"), ["analyst"]),
]


def _route_task(task: str) -> list[str]:
    """关键词路由：返回需执行的职能名列表（去重保序）。"""
    roles: list[str] = []
    for keywords, targets in _ROUTE_RULES:
        if any(kw in task for kw in keywords):
            for t in targets:
                if t not in roles:
                    roles.append(t)
    return roles or ["analyst"]


def _default_payload(role: str) -> dict[str, Any]:
    """每个职能的默认执行参数（无参工具走空参）。"""
    return {}


def run_rule_route(
    db: Session,
    tenant_id: str,
    user_id: str | None,
    task: str,
    payloads: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """规则路由执行：按职能调用工具并汇总（确定性路径，可单测）。"""
    roles = _route_task(task)
    payloads = payloads or {}
    deliverables: list[dict[str, Any]] = []

    for role in roles:
        role_def = DEPARTMENT_ROLES[role]
        for tool_name in role_def["tools"]:
            spec = tool_registry.get(tool_name)
            if spec is None:
                continue
            params = (payloads.get(role) or {}).get(tool_name) or {}
            try:
                result = spec.func(
                    tool_registry.make_context(db, tenant_id, user_id),
                    **params,
                )
            except Exception as exc:  # noqa: BLE001 —— 单职能失败不阻断部门汇报
                result = {"error": f"{tool_name} 执行失败：{exc}"}
            if isinstance(result, dict) and not result.get("error"):
                deliverables.append({
                    "agent": role_def["role"],
                    "tool": tool_name,
                    "result": result,
                })
    return {
        "task": task,
        "routes": [DEPARTMENT_ROLES[r]["role"] for r in roles],
        "deliverables": deliverables,
        "summary": _compose_summary(task, roles, deliverables),
        "engine": "rule",
    }


def _compose_summary(
    task: str, roles: list[str], deliverables: list[dict[str, Any]]
) -> str:
    if not deliverables:
        return "部门未产出有效结果，请补充任务参数或检查数据。"
    role_names = "、".join(DEPARTMENT_ROLES[r]["role"] for r in roles)
    parts = [f"已由{role_names}协同完成。"]
    for d in deliverables:
        res = d["result"]
        brief = "；".join(f"{k}={v}" for k, v in list(res.items())[:4])
        parts.append(f"{d['agent']}（{d['tool']}）：{brief}")
    return "；".join(parts)


def _crew_llm(db: Session) -> Any:
    """从项目配置解析 CrewAI LLM；无配置返回 None（触发规则路由降级）。"""
    cfg = get_default_config(db)
    if cfg is None or not cfg.api_key:
        return None
    try:
        from crewai import LLM

        return LLM(
            model=f"{cfg.provider_type}/{cfg.model_name}",
            base_url=cfg.base_url,
            api_key=cfg.api_key,
        )
    except Exception:  # noqa: BLE001
        return None


def _build_crew(db: Session, tenant_id: str, user_id: str | None) -> Any:
    """构建 CrewAI 部门：CFO(manager) + 职能 Agents，工具绑定 tool_registry。"""
    from crewai import Agent, Crew, Process, Task
    from crewai.tools import tool as crew_tool

    llm = _crew_llm(db)
    if llm is None:
        return None

    def _wrap(spec: Any) -> Any:
        ctx = tool_registry.make_context(db, tenant_id, user_id)

        def run(**kwargs: Any) -> str:
            result = spec.func(ctx, **kwargs)
            return str(result)

        run.__name__ = spec.name
        return crew_tool(name=spec.name, description=spec.description)(run)  # type: ignore[call-overload]

    agents = []
    for key, role_def in DEPARTMENT_ROLES.items():
        tools = [_wrap(tool_registry.get(n)) for n in role_def["tools"] if tool_registry.get(n)]
        agents.append(Agent(
            role=role_def["role"],
            goal=role_def["goal"],
            backstory=f"你是 FinPilot 虚拟财务部门中的{role_def['role']}，直接向 CFO 汇报。",
            tools=tools,
            llm=llm,
            allow_delegation=False,
            verbose=False,
        ))

    cfo = Agent(
        role="首席财务官（CFO）",
        goal="理解老板的业务诉求，分解为财务职能任务并分派给团队，最后向老板汇报",
        backstory="你是 FinPilot 虚拟财务部门的负责人，直接对老板负责，汇报要简洁、用业务语言。",
        llm=llm,
        allow_delegation=True,
        verbose=False,
    )
    crew = Crew(
        agents=agents,  # type: ignore[arg-type]
        manager_agent=cfo,
        process=Process.hierarchical,  # type: ignore[arg-type]
        verbose=False,
    )
    # 预留 task 构造（Task 需在 kickoff 前创建）
    return crew, Task


def run_department_crew(
    db: Session,
    tenant_id: str,
    user_id: str | None,
    task: str,
) -> dict[str, Any]:
    """CrewAI 增强编排：LLM 拆解 → 职能 Agent 执行 → 汇总。失败自动降级规则路由。"""
    try:
        built = _build_crew(db, tenant_id, user_id)
    except Exception:  # noqa: BLE001 —— crewai 未安装/加载失败时降级规则路由
        built = None
    if built is None:
        return run_rule_route(db, tenant_id, user_id, task)
    try:
        crew, TaskCls = built
        TaskCls(
            description=task,
            expected_output="对老板的简洁汇报：结论 + 关键数字 + 依据",
        )
        result = crew.kickoff(inputs={"task": task}) or ""
        return {
            "task": task,
            "result": str(result),
            "engine": "crewai",
        }
    except Exception:  # noqa: BLE001 —— CrewAI 失败不影响对话，降级规则路由
        return run_rule_route(db, tenant_id, user_id, task)


def orchestrate_department(
    db: Session,
    tenant_id: str,
    user_id: str | None,
    task: str,
    use_crew: bool = True,
) -> dict[str, Any]:
    """部门编排入口：优先 CrewAI，不可用/失败走规则路由。"""
    if use_crew:
        result = run_department_crew(db, tenant_id, user_id, task)
        if result.get("engine") == "crewai" and result.get("result"):
            return result
    return run_rule_route(db, tenant_id, user_id, task)
