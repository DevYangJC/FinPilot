"""因子挖掘服务 — 发现财务数据中的 alpha 因子.

专业级量化因子分析工具，覆盖因子计算、IC 评估、多期 IR、中性化、
衰减分析与因子相关性聚类。

支持的因子类型：
- 动量因子 (momentum): revenue_growth、profit_growth（由 prev_revenue/prev_net_profit 计算）
- 价值因子 (value): PE、PB、PS、EV/EBITDA
- 质量因子 (quality): ROE、ROA、gross_margin、net_margin、current_ratio
- 成长因子 (growth): asset_growth
- 波动因子 (volatility): price_volatility、earnings_volatility

评估指标：
- IC (Information Coefficient): 因子值与收益的 Spearman 秩相关系数（含 ties 处理）
- IC t-stat / p-value: 基于 t 分布的统计显著性检验
- IR (Information Ratio): 多期 IC 均值 / IC 标准差（真实 IR，仅在多期评估时有意义）
- IC 胜率: 单期为同向截面配对比例；多期为 IC>0 的周期占比

统计计算使用 scipy（pearsonr / spearmanr / t 分布），替代手写实现。
"""

from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass, field
from typing import Any, TypedDict

from scipy import stats as _stats

from finpilot.shared.financial_utils import safe_float as _safe_float


def _f(value: Any) -> float:
    """安全取数：缺失（None）视为 0.0。

    safe_float 返回 Optional，而调用处的检查均为 ``> 0`` / ``!= 0``，
    0.0 与 None 在这些检查下行为一致；且 None 直接参与比较会抛 TypeError，
    统一收窄避免运行时崩溃。
    """
    return _safe_float(value) or 0.0


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------


@dataclass
class FactorResult:
    """因子评估结果."""

    name: str
    category: str
    values: dict[str, float] = field(default_factory=dict)
    ic: float = 0.0
    ir: float = 0.0
    ic_win_rate: float = 0.0
    ic_mean: float = 0.0
    ic_std: float = 0.0
    rank: int = 0
    description: str = ""
    # 新增统计字段（带默认值，保持向后兼容）
    ic_tstat: float = 0.0
    ic_pvalue: float = 1.0
    n: int = 0


# ---------------------------------------------------------------------------
# 统计工具（scipy 封装，保持旧函数名与返回语义：常量/不足样本返回 0.0）
# ---------------------------------------------------------------------------


def _pearson(x: list[float], y: list[float]) -> float:
    """Pearson 相关系数（scipy.stats.pearsonr）。"""
    if len(x) < 2 or len(x) != len(y) or len(set(x)) < 2 or len(set(y)) < 2:
        return 0.0
    r = _stats.pearsonr(x, y)[0]
    return 0.0 if not math.isfinite(r) else float(r)


def _t_sf_two_tailed(t: float, df: float) -> float:
    """Student t 分布的双尾 p-value（scipy.stats.t.sf）。df <= 0 时返回 1.0。"""
    if df <= 0:
        return 1.0
    return float(_stats.t.sf(abs(t), df) * 2.0)


def _spearman_from_lists(fvals: list[float], rvals: list[float]) -> float:
    """Spearman 秩相关（含 ties 处理，scipy.stats.spearmanr）。"""
    if len(fvals) < 2 or len(fvals) != len(rvals) or len(set(fvals)) < 2 or len(set(rvals)) < 2:
        return 0.0
    r = _stats.spearmanr(fvals, rvals)[0]
    return 0.0 if not math.isfinite(r) else float(r)


# ---------------------------------------------------------------------------
# 因子计算
# ---------------------------------------------------------------------------


def calculate_factors(financial_data: list[dict[str, Any]]) -> list[FactorResult]:
    """从财务数据列表中计算所有因子.

    修复历史问题：移除原先只计算动量但从未存储的死代码循环；
    扩充因子类型至动量 / 价值 / 质量 / 成长 / 波动五大类。

    Args:
        financial_data: 财务数据列表，每个元素是一家公司的财务指标字典。
            识别的字段（均为可选，缺失则对应因子跳过）：
            symbol, revenue, prev_revenue, net_profit, prev_net_profit,
            total_assets, prev_total_assets, total_liabilities, owner_equity,
            operating_cost, current_assets, current_liabilities,
            pe_ratio, pb_ratio, ps_ratio, enterprise_value, ebitda,
            price_volatility, earnings_history

    Returns:
        因子结果列表，每个因子包含所有公司的因子值
    """
    # 用 name -> FactorResult 的字典聚合，避免重复因子合并错误
    factors: dict[str, FactorResult] = {}

    def _set(name: str, category: str, symbol: str, value: float, desc: str) -> None:
        if math.isnan(value) or math.isinf(value):
            return
        fr = factors.get(name)
        if fr is None:
            fr = FactorResult(name=name, category=category, values={}, description=desc)
            factors[name] = fr
        fr.values[symbol] = round(value, 6)

    for company in financial_data:
        symbol = company.get("symbol") or company.get("name") or ""
        if not symbol:
            continue

        # ---- 基础财务项 ----
        revenue = _f(company.get("revenue"))
        prev_revenue = _f(company.get("prev_revenue"))
        net_profit = _f(company.get("net_profit"))
        prev_net_profit = _f(company.get("prev_net_profit"))
        total_assets = _f(company.get("total_assets"))
        prev_total_assets = _f(company.get("prev_total_assets"))
        owner_equity = _f(company.get("owner_equity"))
        operating_cost = _f(company.get("operating_cost"))
        current_assets = _f(company.get("current_assets"))
        current_liabilities = _f(company.get("current_liabilities"))

        # ---- 动量因子（基本面动量：同比变化率）----
        if prev_revenue > 0:
            _set("revenue_growth", "momentum", symbol,
                 (revenue - prev_revenue) / prev_revenue, "营收同比增长率")
        if prev_net_profit != 0:
            _set("profit_growth", "momentum", symbol,
                 (net_profit - prev_net_profit) / abs(prev_net_profit), "净利润同比增长率")

        # ---- 价值因子 ----
        pe = _f(company.get("pe_ratio"))
        pb = _f(company.get("pb_ratio"))
        ps = _f(company.get("ps_ratio"))
        ev = _f(company.get("enterprise_value"))
        ebitda = _f(company.get("ebitda"))
        if pe > 0:
            _set("PE", "value", symbol, pe, "市盈率")
        if pb > 0:
            _set("PB", "value", symbol, pb, "市净率")
        if ps > 0:
            _set("PS", "value", symbol, ps, "市销率")
        if ev > 0 and ebitda > 0:
            _set("EV/EBITDA", "value", symbol, ev / ebitda, "企业价值倍数")

        # ---- 质量因子 ----
        if owner_equity > 0:
            _set("ROE", "quality", symbol, net_profit / owner_equity, "净资产收益率")
        if total_assets > 0:
            _set("ROA", "quality", symbol, net_profit / total_assets, "总资产收益率")
        if revenue > 0:
            _set("gross_margin", "quality", symbol,
                 (revenue - operating_cost) / revenue, "毛利率")
            _set("net_margin", "quality", symbol, net_profit / revenue, "净利率")
        if current_liabilities > 0:
            _set("current_ratio", "quality", symbol,
                 current_assets / current_liabilities, "流动比率")

        # ---- 成长因子 ----
        if prev_total_assets > 0:
            _set("asset_growth", "growth", symbol,
                 (total_assets - prev_total_assets) / prev_total_assets, "总资产同比增长")

        # ---- 波动因子 ----
        price_vol = _f(company.get("price_volatility"))
        if price_vol > 0:
            _set("price_volatility", "volatility", symbol, price_vol, "价格波动率")
        earnings_history = company.get("earnings_history")
        if isinstance(earnings_history, (list, tuple)) and len(earnings_history) >= 2:
            eh = [_f(v) for v in earnings_history]
            eh = [v for v in eh if not (math.isnan(v) or math.isinf(v))]
            if len(eh) >= 2:
                mean_e = sum(eh) / len(eh)
                if mean_e != 0:
                    std_e = statistics.pstdev(eh) if len(eh) > 1 else 0.0
                    _set("earnings_volatility", "volatility", symbol,
                         std_e / abs(mean_e), "盈利波动率（变异系数）")

    return list(factors.values())


# ---------------------------------------------------------------------------
# IC 评估
# ---------------------------------------------------------------------------


class FactorIcResult(TypedDict):
    """evaluate_factor_ic 的返回结构（n 为样本数，int）。"""

    ic: float
    ic_rank: float
    ic_pvalue: float
    ic_tstat: float
    n: int


def evaluate_factor_ic(
    factor_values: dict[str, float],
    forward_returns: dict[str, float],
) -> FactorIcResult:
    """计算因子的 IC (Information Coefficient) 及统计显著性.

    IC = Spearman 秩相关(因子值, 前瞻收益)，含 ties 处理。
    同时返回 t 统计量与双尾 p-value，用于检验 IC 是否显著异于 0。

    Args:
        factor_values: {symbol: factor_value}
        forward_returns: {symbol: forward_return}

    Returns:
        {"ic": float, "ic_rank": float, "ic_pvalue": float, "ic_tstat": float, "n": int}
        - ic_rank: 兼容旧接口，等于 ic
        - n: 有效样本数
        样本不足 (n<3) 或方差为 0 时返回 ic=0, tstat=0, pvalue=1
    """
    common_symbols = sorted(set(factor_values.keys()) & set(forward_returns.keys()))
    n = len(common_symbols)
    if n < 3:
        return {"ic": 0.0, "ic_rank": 0.0, "ic_pvalue": 1.0, "ic_tstat": 0.0, "n": n}

    fvals = [float(factor_values[s]) for s in common_symbols]
    rvals = [float(forward_returns[s]) for s in common_symbols]

    # 全相同值无法排序/相关
    if len(set(fvals)) < 2 or len(set(rvals)) < 2:
        return {"ic": 0.0, "ic_rank": 0.0, "ic_pvalue": 1.0, "ic_tstat": 0.0, "n": n}

    ic = _spearman_from_lists(fvals, rvals)

    # t 统计量：t = ic * sqrt((n-2)/(1-ic^2))，自由度 df = n-2
    denom = 1.0 - ic * ic
    if denom <= 1e-12:
        # |ic| 极接近 1（完全相关），t 趋向无穷，p 趋向 0
        ic_tstat = math.copysign(1e6, ic)
        ic_pvalue = 0.0
    else:
        ic_tstat = ic * math.sqrt((n - 2) / denom)
        ic_pvalue = _t_sf_two_tailed(ic_tstat, n - 2)

    return {
        "ic": round(ic, 6),
        "ic_rank": round(ic, 6),
        "ic_pvalue": ic_pvalue,
        "ic_tstat": ic_tstat,
        "n": n,
    }


def _cross_sectional_win_rate(
    factor_values: dict[str, float],
    forward_returns: dict[str, float],
) -> float:
    """单期 IC 胜率：截面配对中因子方向与收益方向一致的比例.

    对所有股票对 (i, j)，若 sign(f_i - f_j) == sign(r_i - r_j) 记为同向；
    忽略因子或收益相等的配对（ties）。胜率 = 同向配对 / (同向 + 反向配对)。
    """
    common_symbols = sorted(set(factor_values.keys()) & set(forward_returns.keys()))
    n = len(common_symbols)
    if n < 2:
        return 0.0
    fv = [float(factor_values[s]) for s in common_symbols]
    rv = [float(forward_returns[s]) for s in common_symbols]
    concordant = 0
    discordant = 0
    for i in range(n):
        for j in range(i + 1, n):
            df = fv[i] - fv[j]
            dr = rv[i] - rv[j]
            if df == 0 or dr == 0:
                continue  # 忽略 ties
            if (df > 0 and dr > 0) or (df < 0 and dr < 0):
                concordant += 1
            else:
                discordant += 1
    total = concordant + discordant
    if total == 0:
        return 0.0
    return concordant / total


def evaluate_factors(
    factors: list[FactorResult],
    forward_returns: dict[str, float],
) -> list[FactorResult]:
    """单期评估因子列表的 IC / 显著性 / 胜率.

    单期场景下无法得到有意义的 IC 时间序列标准差，因此 ic_std 置 0、
    ir 置 0（真实 IR 请使用 evaluate_factors_multiperiod）。
    显著性由 ic_tstat / ic_pvalue 衡量。

    Args:
        factors: 因子结果列表
        forward_returns: {symbol: forward_return}

    Returns:
        按 |IC| 降序排列并赋予 rank 的因子列表
    """
    for factor in factors:
        ic_result = evaluate_factor_ic(factor.values, forward_returns)
        factor.ic = ic_result["ic"]
        factor.ic_mean = ic_result["ic"]
        # 单期无时间序列，IC 标准差无定义 → ir=0（避免虚假 IR）
        factor.ic_std = 0.0
        factor.ir = 0.0
        factor.ic_tstat = ic_result["ic_tstat"]
        factor.ic_pvalue = ic_result["ic_pvalue"]
        factor.n = ic_result["n"]
        factor.ic_win_rate = _cross_sectional_win_rate(factor.values, forward_returns)

    factors.sort(key=lambda f: abs(f.ic), reverse=True)
    for i, f in enumerate(factors):
        f.rank = i + 1
    return factors


# ---------------------------------------------------------------------------
# 多期评估（真实 IR）
# ---------------------------------------------------------------------------


def evaluate_factors_multiperiod(
    factors: list[FactorResult],
    period_returns: list[dict[str, float]],
) -> list[FactorResult]:
    """多期因子评估，计算真实的 IR (Information Ratio).

    对每个因子，在每个截面周期上计算 IC，得到 IC 时间序列：
    - ic_mean = IC 序列均值
    - ic_std = IC 序列标准差（真实标准差，非伪造）
    - ir = ic_mean / ic_std
    - ic_win_rate = IC > 0 的周期占比
    - ic_tstat = ic_mean / (ic_std / sqrt(n_periods))，IC 均值的 t 统计量
    - ic_pvalue = 对应双尾 p-value

    Args:
        factors: 因子结果列表（values 为截面因子值，跨周期固定）
        period_returns: 每个元素是一个周期的 {symbol: return}

    Returns:
        按 |ic_mean| 降序排列并赋予 rank 的因子列表
    """
    n_periods = len(period_returns)

    for factor in factors:
        if n_periods == 0:
            factor.ic = 0.0
            factor.ic_mean = 0.0
            factor.ic_std = 0.0
            factor.ir = 0.0
            factor.ic_win_rate = 0.0
            factor.ic_tstat = 0.0
            factor.ic_pvalue = 1.0
            factor.n = 0
            continue

        ic_series: list[float] = []
        for period in period_returns:
            ic_series.append(evaluate_factor_ic(factor.values, period)["ic"])

        ic_mean = statistics.fmean(ic_series)
        ic_std = statistics.stdev(ic_series) if n_periods > 1 else 0.0
        ir = ic_mean / ic_std if ic_std > 0 else 0.0
        win_rate = sum(1 for x in ic_series if x > 0) / n_periods

        if ic_std > 0 and n_periods > 1:
            ic_tstat = ic_mean / (ic_std / math.sqrt(n_periods))
            ic_pvalue = _t_sf_two_tailed(ic_tstat, n_periods - 1)
        else:
            ic_tstat = 0.0
            ic_pvalue = 1.0

        factor.ic = ic_mean
        factor.ic_mean = ic_mean
        factor.ic_std = ic_std
        factor.ir = ir
        factor.ic_win_rate = win_rate
        factor.ic_tstat = ic_tstat
        factor.ic_pvalue = ic_pvalue
        factor.n = n_periods

    factors.sort(key=lambda f: abs(f.ic_mean), reverse=True)
    for i, f in enumerate(factors):
        f.rank = i + 1
    return factors


# ---------------------------------------------------------------------------
# 因子中性化
# ---------------------------------------------------------------------------


def neutralize_factor(
    factor_values: dict[str, float],
    neutralization_data: dict[str, dict],
    method: str = "industry",
) -> dict[str, float]:
    """对因子值进行中性化处理，剔除行业 / 市值敞口。

    Args:
        factor_values: {symbol: factor_value}
        neutralization_data: {symbol: {"industry": str, "market_cap": float}}
        method: 中性化方式
            - "industry": 行业中性（各组减去行业均值）
            - "market_cap": 市值中性（对 log(market_cap) 回归取残差）
            - "both": 先行业中性，再对残差做市值中性

    Returns:
        中性化后的因子值 {symbol: value}。
        未提供中性化数据的 symbol 保留原值。
    """
    result: dict[str, float] = dict(factor_values)
    method = (method or "industry").lower()

    # ---- 行业中性 ----
    if method in ("industry", "both"):
        groups: dict[str, list[str]] = {}
        for sym in factor_values:
            info = neutralization_data.get(sym)
            if not isinstance(info, dict):
                continue
            industry = info.get("industry")
            if not industry:
                continue
            groups.setdefault(str(industry), []).append(sym)
        for _industry, syms in groups.items():
            vals = [float(factor_values[s]) for s in syms]
            mean = sum(vals) / len(vals)
            for s in syms:
                result[s] = float(factor_values[s]) - mean

    # ---- 市值中性 ----
    if method in ("market_cap", "both"):
        candidates = [
            s for s in result
            if s in neutralization_data
            and isinstance(neutralization_data[s], dict)
            and _f(neutralization_data[s].get("market_cap")) > 0
        ]
        if len(candidates) >= 2:
            xs = [math.log(_f(neutralization_data[s].get("market_cap"))) for s in candidates]
            ys = [result[s] for s in candidates]
            mx = sum(xs) / len(xs)
            my = sum(ys) / len(ys)
            sxx = sum((x - mx) ** 2 for x in xs)
            sxy = sum((xs[i] - mx) * (ys[i] - my) for i in range(len(xs)))
            slope = sxy / sxx if sxx > 0 else 0.0
            intercept = my - slope * mx
            for s in candidates:
                mcap = _f(neutralization_data[s].get("market_cap"))
                result[s] = result[s] - (intercept + slope * math.log(mcap))

    return result


# ---------------------------------------------------------------------------
# 因子衰减分析
# ---------------------------------------------------------------------------


def analyze_factor_decay(
    factor_values: dict[str, float],
    period_returns: list[dict[str, float]],
    max_lag: int = 12,
) -> dict[str, Any]:
    """分析因子预测能力的衰减（half-life）.

    将因子值（截面固定）与未来第 lag 期的收益计算 IC，观察 IC 随 lag 的变化。

    Args:
        factor_values: {symbol: factor_value}（基期截面）
        period_returns: 每个元素为一个未来周期的 {symbol: return}
        max_lag: 最大考察期数

    Returns:
        {
            "lag_results": [{"lag", "ic", "tstat", "pvalue", "n"}, ...],
            "half_life": int,
            "decay_summary": str,
        }
        half_life: |IC| 衰减至峰值一半时的期数；若始终未跌破则取最后一期。
    """
    n_periods = len(period_returns)
    lag_results: list[dict[str, Any]] = []
    for lag in range(1, max_lag + 1):
        if lag - 1 >= n_periods:
            break
        ret = period_returns[lag - 1]
        res = evaluate_factor_ic(factor_values, ret)
        lag_results.append({
            "lag": lag,
            "ic": res["ic"],
            "tstat": res["ic_tstat"],
            "pvalue": res["ic_pvalue"],
            "n": res["n"],
        })

    # 半衰期：|IC| 跌破峰值绝对值一半的首个 lag
    half_life = 0
    if lag_results:
        peak_abs = max(abs(r["ic"]) for r in lag_results)
        if peak_abs > 0:
            half_threshold = 0.5 * peak_abs
            peak_idx = max(range(len(lag_results)), key=lambda i: abs(lag_results[i]["ic"]))
            half_life = lag_results[-1]["lag"]  # 默认：从未衰减到一半
            for i in range(peak_idx, len(lag_results)):
                if abs(lag_results[i]["ic"]) <= half_threshold:
                    half_life = lag_results[i]["lag"]
                    break

    # 衰减描述
    if not lag_results:
        decay_summary = "无可用周期数据，无法分析衰减。"
    else:
        peak_ic = max(lag_results, key=lambda r: abs(r["ic"]))["ic"]
        final_ic = lag_results[-1]["ic"]
        if half_life <= 2:
            speed = "极快"
        elif half_life <= 4:
            speed = "较快"
        elif half_life <= 8:
            speed = "中等"
        else:
            speed = "较慢"
        decay_summary = (
            f"因子预测能力衰减{speed}：峰值 IC={peak_ic:.4f}，"
            f"半衰期约 {half_life} 期，期末(lag={lag_results[-1]['lag']}) IC={final_ic:.4f}。"
        )

    return {
        "lag_results": lag_results,
        "half_life": half_life,
        "decay_summary": decay_summary,
    }


# ---------------------------------------------------------------------------
# 因子相关性 / 聚类
# ---------------------------------------------------------------------------


def analyze_factor_correlation(factors: list[FactorResult]) -> dict[str, Any]:
    """计算因子间两两相关性并做简单聚类。

    Args:
        factors: 因子结果列表

    Returns:
        {
            "correlation_matrix": {factor_name: {factor_name: corr}},
            "correlated_pairs": [{"factor1", "factor2", "correlation"}],
            "clusters": [[factor_name, ...], ...],
        }
        高相关阈值默认 |corr| > 0.7。
    """
    threshold = 0.7
    names = [f.name for f in factors]

    # 相关性矩阵（对共同 symbol 取 Pearson）
    corr: dict[str, dict[str, float]] = {name: {name: 1.0} for name in names}
    for i, fi in enumerate(factors):
        for j in range(i, len(factors)):
            fj = factors[j]
            common = set(fi.values.keys()) & set(fj.values.keys())
            if len(common) < 3:
                c = 0.0
            else:
                syms = sorted(common)
                xs = [float(fi.values[s]) for s in syms]
                ys = [float(fj.values[s]) for s in syms]
                if len(set(xs)) < 2 or len(set(ys)) < 2:
                    c = 0.0
                else:
                    c = round(_pearson(xs, ys), 4)
            corr[fi.name][fj.name] = c
            corr[fj.name][fi.name] = c

    # 高相关对
    correlated_pairs: list[dict[str, Any]] = []
    for i in range(len(factors)):
        for j in range(i + 1, len(factors)):
            c = corr[factors[i].name][factors[j].name]
            if abs(c) > threshold:
                correlated_pairs.append({
                    "factor1": factors[i].name,
                    "factor2": factors[j].name,
                    "correlation": c,
                })

    # 并查集聚类
    parent = {name: name for name in names}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for i in range(len(factors)):
        for j in range(i + 1, len(factors)):
            if abs(corr[factors[i].name][factors[j].name]) > threshold:
                union(factors[i].name, factors[j].name)

    groups: dict[str, list[str]] = {}
    for name in names:
        groups.setdefault(find(name), []).append(name)
    clusters = list(groups.values())

    return {
        "correlation_matrix": corr,
        "correlated_pairs": correlated_pairs,
        "clusters": clusters,
    }


# ---------------------------------------------------------------------------
# 深度因子挖掘流水线
# ---------------------------------------------------------------------------


def mine_factors_deep(
    financial_data: list[dict[str, Any]],
    forward_returns: dict[str, float] | None = None,
    period_returns: list[dict[str, float]] | None = None,
    neutralization_data: dict[str, dict] | None = None,
    max_decay_lag: int = 12,
) -> dict[str, Any]:
    """完整深度因子挖掘流水线.

    依次执行：
    1. 计算全部因子
    2. 若提供 neutralization_data：中性化（含市值则 both，否则 industry）
    3. 若提供 period_returns：多期评估（真实 IR）
    4. 若提供 forward_returns：单期评估
    5. 若提供 period_returns：逐因子衰减分析
    6. 因子相关性 / 聚类分析
    7. 汇总报告

    Args:
        financial_data: 公司财务数据列表
        forward_returns: 单期前瞻收益 {symbol: return}（可选）
        period_returns: 多期收益序列，每个元素为 {symbol: return}（可选）
        neutralization_data: 中性化数据 {symbol: {"industry", "market_cap"}}（可选）
        max_decay_lag: 衰减分析最大期数

    Returns:
        综合报告字典，包含 factors / multiperiod_evaluation /
        single_period_evaluation / neutralization_applied /
        decay_analysis / correlation_analysis / summary。
    """
    # 1. 计算因子
    factors = calculate_factors(financial_data)

    # 2. 中性化
    neutralization_applied = False
    neutralization_method = None
    if neutralization_data:
        has_mcap = any(
            isinstance(v, dict) and _f(v.get("market_cap")) > 0
            for v in neutralization_data.values()
        )
        neutralization_method = "both" if has_mcap else "industry"
        for f in factors:
            f.values = neutralize_factor(f.values, neutralization_data, method=neutralization_method)
        neutralization_applied = True

    # 3. 多期评估（真实 IR）
    multiperiod_evaluation: list[dict[str, Any]] | None = None
    if period_returns:
        factors = evaluate_factors_multiperiod(factors, period_returns)
        multiperiod_evaluation = [asdict(f) for f in factors]

    # 4. 单期评估
    single_period_evaluation: list[dict[str, Any]] | None = None
    if forward_returns:
        factors = evaluate_factors(factors, forward_returns)
        single_period_evaluation = [asdict(f) for f in factors]

    # 5. 衰减分析
    decay_analysis: dict[str, Any] | None = None
    if period_returns:
        decay_analysis = {}
        for f in factors:
            decay_analysis[f.name] = analyze_factor_decay(
                f.values, period_returns, max_lag=max_decay_lag
            )

    # 6. 相关性分析
    correlation_analysis = analyze_factor_correlation(factors)

    # 7. 汇总
    summary_parts = [f"共计算 {len(factors)} 个因子"]
    if neutralization_applied:
        summary_parts.append(f"已应用中性化({neutralization_method})")
    if multiperiod_evaluation is not None:
        sig_multi = [
            f for f in factors
            if abs(f.ic_mean) > 0.03 and f.ic_pvalue < 0.05
        ]
        summary_parts.append(
            f"多期评估: {len(sig_multi)} 个因子显著(|IC均值|>0.03 且 p<0.05)"
        )
        if factors:
            best_ir = max(factors, key=lambda f: abs(f.ir))
            summary_parts.append(
                f"最强 IR 因子: {best_ir.name}(IR={best_ir.ir:.4f})"
            )
    if single_period_evaluation is not None:
        sig_single = [
            f for f in factors
            if abs(f.ic) > 0.03 and f.ic_pvalue < 0.05
        ]
        summary_parts.append(
            f"单期评估: {len(sig_single)} 个因子显著(|IC|>0.03 且 p<0.05)"
        )
        if factors:
            best_ic = max(factors, key=lambda f: abs(f.ic))
            summary_parts.append(
                f"最强 IC 因子: {best_ic.name}(IC={best_ic.ic:.4f})"
            )
    if correlation_analysis["correlated_pairs"]:
        summary_parts.append(
            f"高相关因子对(|r|>0.7): {len(correlation_analysis['correlated_pairs'])} 对, "
            f"聚类数: {len(correlation_analysis['clusters'])}"
        )

    return {
        "factors": [asdict(f) for f in factors],
        "multiperiod_evaluation": multiperiod_evaluation,
        "single_period_evaluation": single_period_evaluation,
        "neutralization_applied": neutralization_applied,
        "neutralization_method": neutralization_method,
        "decay_analysis": decay_analysis,
        "correlation_analysis": correlation_analysis,
        "summary": "；".join(summary_parts) + "。",
    }


# ---------------------------------------------------------------------------
# 向后兼容：旧版完整流程
# ---------------------------------------------------------------------------


def mine_factors(
    financial_data: list[dict[str, Any]],
    forward_returns: dict[str, float] | None = None,
) -> dict[str, Any]:
    """完整因子挖掘流程（旧版接口，保持向后兼容）.

    Args:
        financial_data: 公司财务数据列表
        forward_returns: 前瞻收益 {symbol: return}，可选

    Returns:
        {"factors": [...], "best_factors": [...], "summary": "..."}
    """
    factors = calculate_factors(financial_data)

    if forward_returns:
        factors = evaluate_factors(factors, forward_returns)
        best_factors = [asdict(f) for f in factors[:5]]
    else:
        for f in factors:
            f.ic = 0.0
            f.ir = 0.0
        best_factors = [asdict(f) for f in factors[:5]]

    summary = f"共计算 {len(factors)} 个因子"
    if forward_returns:
        significant = [f for f in factors if abs(f.ic) > 0.03]
        summary += f"，其中 {len(significant)} 个显著 (|IC|>0.03)"
        if significant:
            best = significant[0]
            summary += f"，最强因子: {best.name} (IC={best.ic:.4f})"

    return {
        "factors": [asdict(f) for f in factors],
        "best_factors": best_factors,
        "summary": summary,
    }
