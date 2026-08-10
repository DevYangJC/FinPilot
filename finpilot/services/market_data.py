# -*- coding: utf-8 -*-
"""实时行情与公司数据服务（扩展能力：外部财务数据源）。

基于 ``yfinance`` 提供实时/历史行情、公司基本面与财务数据。
供 ReAct 工具（``market_quote`` / ``market_financials``）与潜在的数据连接器消费。

设计：
- 每个方法都返回可序列化 dict，网络/解析失败时返回 ``{"error": ...}``，不抛异常
- 带超时与缓存（进程内 TTL），避免对上游频繁请求
- yfinance 为免费公共数据源；生产可按 DataConnection(type=market_data) 扩展供应商
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

_LOOKUP_TTL = 60.0  # 秒
_cache: dict[str, tuple[float, Any]] = {}
_cache_lock = threading.Lock()


def _cached(key: str, ttl: float = _LOOKUP_TTL):
    def deco(fn):
        def wrapper(*args, **kwargs):
            cache_key = f"{key}:{args}:{sorted(kwargs.items())}"
            with _cache_lock:
                hit = _cache.get(cache_key)
                if hit and time.monotonic() - hit[0] < ttl:
                    return hit[1]
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                logger.warning("market_data_%s_failed: %s", key, exc)
                return {"error": f"获取失败: {exc}"}
            with _cache_lock:
                _cache[cache_key] = (time.monotonic(), result)
            return result
        return wrapper
    return deco


def _ticker(symbol: str):
    import yfinance as yf
    return yf.Ticker(symbol)


def _valid_symbol(symbol: str) -> bool:
    s = (symbol or "").strip().upper()
    # 常见 A股(XXXX.SS/.SZ)、港股(XXXX.HK)、美股(XXX) 代码形态
    return bool(s) and 1 <= len(s.split(".")[0]) <= 6


@_cached("quote")
def get_quote(symbol: str) -> dict[str, Any]:
    """实时行情快照：最新价、涨跌、成交量、市值等。"""
    symbol = (symbol or "").strip().upper()
    if not _valid_symbol(symbol):
        return {"error": f"无效代码: {symbol}"}
    info = _ticker(symbol).fast_info
    price = getattr(info, "last_price", None)
    return {
        "symbol": symbol,
        "price": price,
        "previous_close": getattr(info, "previous_close", None),
        "open": getattr(info, "open", None),
        "day_high": getattr(info, "day_high", None),
        "day_low": getattr(info, "day_low", None),
        "volume": getattr(info, "last_volume", None),
        "market_cap": getattr(info, "market_cap", None),
        "currency": getattr(info, "currency", None),
        "exchange": getattr(info, "exchange", None),
    }


@_cached("history")
def get_history(symbol: str, period: str = "3mo", interval: str = "1d") -> dict[str, Any]:
    """历史K线：返回 OHLC + volume 列表（最多 100 根）。"""
    symbol = (symbol or "").strip().upper()
    if not _valid_symbol(symbol):
        return {"error": f"无效代码: {symbol}"}
    df = _ticker(symbol).history(period=period, interval=interval)
    if df is None or df.empty:
        return {"error": f"无历史数据: {symbol}"}
    df = df.tail(100).reset_index()
    cols = [c for c in ("Open", "High", "Low", "Close", "Volume") if c in df.columns]
    rows = [
        {
            "date": str(r.get("Date", "") or r.get("Datetime", "")),
            "open": round(float(r["Open"]), 4) if "Open" in cols else None,
            "high": round(float(r["High"]), 4) if "High" in cols else None,
            "low": round(float(r["Low"]), 4) if "Low" in cols else None,
            "close": round(float(r["Close"]), 4) if "Close" in cols else None,
            "volume": int(r["Volume"]) if "Volume" in cols else None,
        }
        for _, r in df.iterrows()
    ]
    return {"symbol": symbol, "period": period, "interval": interval, "candles": rows}


@_cached("company")
def get_company_info(symbol: str) -> dict[str, Any]:
    """公司基本面：名称、行业、市值、关键财务指标。"""
    symbol = (symbol or "").strip().upper()
    if not _valid_symbol(symbol):
        return {"error": f"无效代码: {symbol}"}
    t = _ticker(symbol)
    info = t.info or {}
    keys = (
        "shortName", "longName", "sector", "industry", "marketCap",
        "trailingPE", "forwardPE", "dividendYield", "profitMargins",
        "returnOnEquity", "debtToEquity", "currentRatio", "totalRevenue",
        "revenueGrowth", "grossMargins", "operatingMargins",
        "sharesOutstanding", "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "currency",
    )
    return {"symbol": symbol, **{k: info.get(k) for k in keys}}


@_cached("financials")
def get_financials(symbol: str, statement: str = "income") -> dict[str, Any]:
    """财务报表摘要（income/balance/cashflow），返回最近 4 期。"""
    symbol = (symbol or "").strip().upper()
    if not _valid_symbol(symbol):
        return {"error": f"无效代码: {symbol}"}
    t = _ticker(symbol)
    method = {
        "income": lambda: t.income_stmt,
        "balance": lambda: t.balance_sheet,
        "cashflow": lambda: t.cashflow,
    }.get((statement or "income").lower())
    if method is None:
        return {"error": f"未知报表类型: {statement}"}
    df = method()
    if df is None or df.empty:
        return {"error": f"无 {statement} 数据: {symbol}"}
    df = df.iloc[:, :4]
    periods = [str(c) for c in df.columns]
    rows = [
        {
            "item": str(idx),
            **{f"p{i}": (round(float(v), 2) if isinstance(v, (int, float)) else str(v))
               for i, v in enumerate(row)},
        }
        for idx, row in df.iterrows()
    ]
    return {"symbol": symbol, "statement": statement, "periods": periods, "rows": rows[:40]}
