"""税务服务 — 增值税 / 附加税 / 企业所得税计算（虚拟财务部门税务专员）。

税率采用境内常用默认值，可按参数覆盖；后续可扩展为按租户配置税率表。
"""
from __future__ import annotations

from typing import Any

# 默认税率（一般纳税人常见档）
DEFAULT_VAT_RATE = 0.13        # 增值税率（销售货物）
SERVICE_VAT_RATE = 0.06        # 增值税率（现代服务/金融）
SURTAX_RATE = 0.12             # 附加税费合计（城建税 7% + 教育附加 3% + 地方教育附加 2%）
CORPORATE_TAX_RATE = 0.25      # 企业所得税（标准档）
SMALL_PROFIT_RATE = 0.05       # 小微企业优惠档（年应纳税所得额 ≤ 300 万）


def compute_vat(amount: float, rate: float = DEFAULT_VAT_RATE) -> float:
    """销项税额 = 含税/不含税金额 × 税率（按不含税口径）。"""
    return round(amount * rate, 2)


def compute_surtax(vat_amount: float, rate: float = SURTAX_RATE) -> float:
    """附加税费 = 增值税额 × 附加税率。"""
    return round(vat_amount * rate, 2)


def compute_cit(profit: float, rate: float | None = None) -> float:
    """企业所得税 = 应纳税所得额 × 税率（小微优惠档自动判定）。"""
    if rate is None:
        rate = SMALL_PROFIT_RATE if profit <= 3_000_000 else CORPORATE_TAX_RATE
    return round(max(profit, 0) * rate, 2)


def compute_tax_bundle(
    sales_amount: float,
    profit: float,
    vat_rate: float = DEFAULT_VAT_RATE,
) -> dict[str, Any]:
    """老板视角的税负汇总：销项税、附加税、所得税与合计。"""
    vat = compute_vat(sales_amount, vat_rate)
    surtax = compute_surtax(vat)
    cit = compute_cit(profit)
    return {
        "sales_amount": round(sales_amount, 2),
        "vat_rate": vat_rate,
        "output_vat": vat,
        "surtax": surtax,
        "corporate_income_tax": cit,
        "total_tax": round(vat + surtax + cit, 2),
        "note": "增值税=销售额×税率；附加税=增值税×12%；所得税=利润×税率(小微≤300万按5%)",
    }
