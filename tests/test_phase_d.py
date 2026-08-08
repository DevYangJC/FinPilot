"""阶段D 功能测试：税务 / 资金 / 成本 / 凭证智能录入 / 部门路由扩展。"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from finpilot.database.models import Base, Invoice
from finpilot.services import accounting, cost, taxation, treasury, voucher_parser
from finpilot.services.finance_department import DEPARTMENT_ROLES, _route_task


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


def _codes(db):
    return {a.code: a.id for a in accounting.resolve_account_codes(db, "t1").values()}


# ---------- 税务 ----------
def test_tax_bundle():
    r = taxation.compute_tax_bundle(sales_amount=1_000_000, profit=200_000)
    assert r["output_vat"] == 130_000.0        # 100万 × 13%
    assert r["surtax"] == 15_600.0             # 13万 × 12%
    assert r["corporate_income_tax"] == 10_000.0  # 20万 × 5%（小微）
    assert r["total_tax"] == 155_600.0


def test_cit_tier():
    assert taxation.compute_cit(1_000_000) == 50_000.0       # 小微 5%
    assert taxation.compute_cit(5_000_000) == 1_250_000.0    # 标准 25%


# ---------- 资金 ----------
def test_cash_position_and_forecast(db):
    codes = _codes(db)
    accounting.create_journal(
        db, "t1", 1, dt.datetime(2026, 8, 1),
        lines=[
            {"account_id": codes["1002"], "debit_amount": 50_000.0},
            {"account_id": codes["6001"], "credit_amount": 50_000.0},
        ],
    )
    db.add_all([
        Invoice(tenant_id="t1", invoice_number="AR-001", invoice_type="receivable",
                amount=10_000, total_amount=10_000, status="pending",
                due_date=dt.date.today() + dt.timedelta(days=10)),
        Invoice(tenant_id="t1", invoice_number="AP-001", invoice_type="payable",
                amount=20_000, total_amount=20_000, status="pending",
                due_date=dt.date.today() + dt.timedelta(days=5)),
    ])
    db.commit()

    pos = treasury.cash_position(db, "t1")
    assert pos["bank_balance"] == 50_000.0
    assert pos["net_position"] == 50_000.0

    f = treasury.cash_forecast(db, "t1", days=30)
    assert f["incoming_receivables"] == 10_000.0
    assert f["outgoing_payables"] == 20_000.0
    assert f["projected_position"] == 40_000.0
    assert f["warning"] is False


# ---------- 成本 ----------
def test_cost_summary(db):
    codes = _codes(db)
    accounting.create_journal(
        db, "t1", 1, dt.datetime(2026, 8, 5),
        lines=[
            {"account_id": codes["1002"], "debit_amount": 0.0, "credit_amount": 3_000.0},
            {"account_id": codes["6602"], "debit_amount": 3_000.0, "credit_amount": 0.0},
        ],
        description="办公费用",
    )
    r = cost.cost_summary(db, "t1")
    assert r["total_expense"] == 3_000.0
    assert any(i["code"] == "6602" and i["amount"] == 3_000.0 for i in r["items"])


# ---------- 凭证智能录入 ----------
def test_parse_voucher_text(db):
    parsed = voucher_parser.parse_voucher_text(db, "t1", "借银行存款 5000 贷主营业务收入 5000")
    assert "error" not in parsed
    lines = parsed["lines"]
    assert len(lines) == 2
    assert lines[0]["debit_amount"] == 5000.0
    assert lines[1]["credit_amount"] == 5000.0


def test_parse_voucher_unbalanced(db):
    r = voucher_parser.parse_voucher_text(db, "t1", "借银行存款 5000 贷主营业务收入 4000")
    assert "error" in r
    assert "不平衡" in r["error"]


def test_parse_voucher_unknown_account(db):
    r = voucher_parser.parse_voucher_text(db, "t1", "借外星科目 100 贷银行存款 100")
    assert "error" in r


# ---------- 部门路由扩展 ----------
def test_route_new_functions():
    assert "tax" in _route_task("这个月要交多少税")
    assert "treasury" in _route_task("未来现金流预测")
    assert "cost" in _route_task("这个月费用花了多少")
    assert "data" in _route_task("查一下 600519 行情")


def test_department_roles_extended():
    assert set(DEPARTMENT_ROLES.keys()) == {
        "accounting", "analyst", "document", "risk", "tax", "treasury", "cost", "data",
    }
