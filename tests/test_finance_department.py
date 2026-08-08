"""财务部门编排测试：规则路由 / 职能执行 / 降级路径。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from finpilot.database.models import Base
from finpilot.services import accounting
from finpilot.services.finance_department import (
    DEPARTMENT_ROLES,
    _route_task,
    run_rule_route,
)


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    accounting.seed_default_accounts(s, "t1")
    yield s
    s.close()


def _seed_revenue(db):
    """预置一笔收入：借银行存款 10000 / 贷主营业务收入 10000。"""
    codes = {a.code: a.id for a in accounting.resolve_account_codes(db, "t1").values()}
    accounting.create_journal(
        db, "t1", user_id=1,
        entry_date=__import__("datetime").datetime(2026, 8, 1),
        lines=[
            {"account_id": codes["1002"], "debit_amount": 10000.0},
            {"account_id": codes["6001"], "credit_amount": 10000.0},
        ],
    )


def test_route_task_keywords():
    assert "accounting" in _route_task("记一笔账：购买办公用品")
    assert "analyst" in _route_task("查一下这个月收入多少")
    assert "risk" in _route_task("查一下异常大额支出")
    assert "document" in _route_task("分析这份PDF报告")
    assert _route_task("随机问题") == ["analyst"]


def test_rule_route_accounting_query(db):
    _seed_revenue(db)
    result = run_rule_route(db, "t1", "1", "现金还有多少")
    assert result["engine"] == "rule"
    assert "核算会计" in [r["agent"] for r in result["deliverables"]]
    # account_balances 应返回 10000（银行存款余额）
    bal = next(
        (d for d in result["deliverables"] if d["tool"] == "account_balances"),
        None,
    )
    assert bal is not None
    cash = next(x for x in bal["result"]["balances"] if x["code"] == "1002")
    assert cash["balance"] == 10000.0


def test_rule_route_multi_role(db):
    _seed_revenue(db)
    # 路由层：资金类任务应路由到核算 + 分析两个职能
    assert _route_task("这个月现金够发工资吗") == ["accounting", "analyst"]
    result = run_rule_route(db, "t1", "1", "这个月现金够发工资吗")
    agents = [r["agent"] for r in result["deliverables"]]
    # 核算会计的无参工具（科目余额）确定性产出；分析依赖数据，不强制
    assert "核算会计" in agents
    assert result["summary"]


def test_rule_route_no_llm_degrades_gracefully(db):
    # 无 LLM 配置时 orchestrate 应走规则路由而非抛错
    from finpilot.services.finance_department import orchestrate_department

    _seed_revenue(db)
    result = orchestrate_department(db, "t1", "1", "现金还有多少", use_crew=True)
    assert result["engine"] == "rule"
    assert result["deliverables"]


def test_department_roles_cover_core_functions():
    assert set(DEPARTMENT_ROLES.keys()) == {
        "accounting", "analyst", "document", "risk", "tax", "treasury", "cost", "data",
    }
    # 每个职能至少绑定一个现有工具
    from finpilot.agent.tool_registry import tool_registry

    for role, defn in DEPARTMENT_ROLES.items():
        for t in defn["tools"]:
            assert tool_registry.get(t) is not None, f"{role}.{t} 未注册"
