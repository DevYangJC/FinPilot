# -*- coding: utf-8 -*-
"""扩展4：实时行情数据服务与 agent 工具测试（mock yfinance，不依赖外网）。"""
from unittest import mock


class _FakeFastInfo:
    last_price = 100.5
    previous_close = 99.0
    open = 99.5
    day_high = 101.0
    day_low = 98.5
    last_volume = 1000000
    market_cap = 1_000_000_000_000
    currency = "USD"
    exchange = "NASDAQ"


class _FakeTicker:
    def __init__(self, symbol):
        self.symbol = symbol
        self.info = {
            "shortName": "Apple Inc.", "sector": "Technology",
            "marketCap": 1_000_000_000_000, "trailingPE": 30.0,
            "currency": "USD",
        }

    @property
    def fast_info(self):
        return _FakeFastInfo()

    def history(self, **kwargs):
        import pandas as pd
        return pd.DataFrame({
            "Open": [99.0, 100.0], "High": [100.0, 101.0],
            "Low": [98.0, 99.0], "Close": [100.0, 100.5],
            "Volume": [900000, 1000000],
        })

    @property
    def income_stmt(self):
        import pandas as pd
        return pd.DataFrame({
            "2024-12-31": [394328000000, 100000000000],
            "2023-12-31": [383285000000, 97000000000],
        }, index=["Total Revenue", "Net Income"])

    @property
    def balance_sheet(self):
        import pandas as pd
        return pd.DataFrame({"2024-12-31": [350000000000], "2023-12-31": [320000000000]},
                            index=["Total Assets"])

    @property
    def cashflow(self):
        import pandas as pd
        return pd.DataFrame({"2024-12-31": [110000000000], "2023-12-31": [100000000000]},
                            index=["Operating Cash Flow"])


def _fake_ticker(symbol):
    return _FakeTicker(symbol)


class TestMarketData:
    @mock.patch("yfinance.Ticker", side_effect=_fake_ticker)
    def test_quote(self, _m):
        from finpilot.services.market_data import get_quote
        r = get_quote("AAPL")
        assert r["price"] == 100.5
        assert r["currency"] == "USD"

    @mock.patch("yfinance.Ticker", side_effect=_fake_ticker)
    def test_history(self, _m):
        from finpilot.services.market_data import get_history
        r = get_history("AAPL", period="1mo")
        assert len(r["candles"]) == 2
        assert r["candles"][-1]["close"] == 100.5

    @mock.patch("yfinance.Ticker", side_effect=_fake_ticker)
    def test_company_info(self, _m):
        from finpilot.services.market_data import get_company_info
        r = get_company_info("AAPL")
        assert r["shortName"] == "Apple Inc."

    @mock.patch("yfinance.Ticker", side_effect=_fake_ticker)
    def test_financials(self, _m):
        from finpilot.services.market_data import get_financials
        r = get_financials("AAPL", "income")
        assert r["statement"] == "income"
        assert r["periods"][0] == "2024-12-31"

    def test_invalid_symbol(self):
        from finpilot.services.market_data import get_quote
        r = get_quote("")
        assert "error" in r

    def test_tools_registered(self):
        from finpilot.agent.tools import tool_registry
        for name in ("market_quote", "market_financials"):
            assert tool_registry.get(name) is not None, f"{name} 未注册"
