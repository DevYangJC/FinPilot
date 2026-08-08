"""账务服务测试：标准科目表 / 凭证过账 / 试算平衡 / 期间结账。"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from finpilot.database.models import Base, Account, PostingJournal
from finpilot.services import accounting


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
    yield s
    s.close()


def _account_id(db, code: str) -> int:
    return db.query(Account).filter(Account.code == code).first().id


def test_seed_default_accounts(db):
    n = accounting.seed_default_accounts(db, "t1")
    assert n == len(accounting.DEFAULT_ACCOUNTS)
    # 幂等：二次播种为 0
    assert accounting.seed_default_accounts(db, "t1") == 0


def test_create_journal_balanced(db):
    accounting.seed_default_accounts(db, "t1")
    cash = _account_id(db, "1002")      # 银行存款（资产，借方增）
    revenue = _account_id(db, "6001")    # 主营业务收入（贷方增）

    j = accounting.create_journal(
        db, "t1", user_id=1,
        entry_date=dt.datetime(2026, 8, 8),
        lines=[
            {"account_id": cash, "debit_amount": 1000.0},
            {"account_id": revenue, "credit_amount": 1000.0},
        ],
        description="收到货款",
    )
    assert j.journal_number.startswith("JZ-2026-08-")
    assert j.total_debit == 1000.0 and j.total_credit == 1000.0

    tb = accounting.trial_balance(db, "t1", j.period_id)
    assert tb["balanced"] is True
    assert tb["total_debit"] == 1000.0


def test_create_journal_rejects_unbalanced(db):
    accounting.seed_default_accounts(db, "t1")
    cash = _account_id(db, "1002")
    revenue = _account_id(db, "6001")
    with pytest.raises(ValueError, match="借贷不平衡"):
        accounting.create_journal(
            db, "t1", user_id=1,
            entry_date=dt.datetime(2026, 8, 8),
            lines=[
                {"account_id": cash, "debit_amount": 1000.0},
                {"account_id": revenue, "credit_amount": 999.0},
            ],
        )


def test_close_period_blocks_new_journals(db):
    accounting.seed_default_accounts(db, "t1")
    cash = _account_id(db, "1002")
    revenue = _account_id(db, "6001")
    j = accounting.create_journal(
        db, "t1", user_id=1,
        entry_date=dt.datetime(2026, 8, 8),
        lines=[
            {"account_id": cash, "debit_amount": 100.0},
            {"account_id": revenue, "credit_amount": 100.0},
        ],
    )
    accounting.close_period(db, "t1", j.period_id, user_id=1)
    with pytest.raises(ValueError, match="已结账"):
        accounting.create_journal(
            db, "t1", user_id=1,
            entry_date=dt.datetime(2026, 8, 15),
            lines=[
                {"account_id": cash, "debit_amount": 50.0},
                {"account_id": revenue, "credit_amount": 50.0},
            ],
        )


def test_account_balances(db):
    accounting.seed_default_accounts(db, "t1")
    cash = _account_id(db, "1002")
    revenue = _account_id(db, "6001")
    accounting.create_journal(
        db, "t1", user_id=1,
        entry_date=dt.datetime(2026, 8, 8),
        lines=[
            {"account_id": cash, "debit_amount": 300.0},
            {"account_id": revenue, "credit_amount": 300.0},
        ],
    )
    balances = {b["code"]: b["balance"] for b in accounting.account_balances(db, "t1")}
    assert balances["1002"] == 300.0   # 资产借方余额
    assert balances["6001"] == -300.0  # 收入贷方余额（借-贷为负）


def test_general_ledger(db):
    accounting.seed_default_accounts(db, "t1")
    cash = _account_id(db, "1002")
    revenue = _account_id(db, "6001")
    j = accounting.create_journal(
        db, "t1", user_id=1,
        entry_date=dt.datetime(2026, 8, 8),
        lines=[
            {"account_id": cash, "debit_amount": 100.0},
            {"account_id": revenue, "credit_amount": 100.0},
        ],
    )
    ledger = accounting.general_ledger(db, "t1", j.period_id)
    assert len(ledger) == 2
    assert all(entry["journal_number"] == j.journal_number for entry in ledger)


def test_journal_number_increments_per_period(db):
    accounting.seed_default_accounts(db, "t1")
    cash = _account_id(db, "1002")
    revenue = _account_id(db, "6001")
    lines = [
        {"account_id": cash, "debit_amount": 10.0},
        {"account_id": revenue, "credit_amount": 10.0},
    ]
    j1 = accounting.create_journal(db, "t1", 1, dt.datetime(2026, 8, 1), lines)
    j2 = accounting.create_journal(db, "t1", 1, dt.datetime(2026, 8, 2), lines)
    assert j1.journal_number.endswith("-0001")
    assert j2.journal_number.endswith("-0002")
    assert PostingJournal.journal_number is not None
