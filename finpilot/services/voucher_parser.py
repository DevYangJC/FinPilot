"""凭证智能录入 — 口述/文本记账解析（虚拟财务部门数据专员）。

规则解析老板口述（如"借银行存款 5000 贷主营业务收入 5000"）为结构化分录，
供 post_journal 过账；解析失败返回可读错误，由上层提示补充。
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from .accounting import resolve_account_codes


def _match_account(text: str, accounts: dict[str, Any]) -> tuple[str, Any] | None:
    """在文本中匹配科目：优先科目名包含，其次科目编码。"""
    for code, acct in accounts.items():
        if acct.name and acct.name in text:
            return code, acct
    return None


def parse_voucher_text(
    db: Session, tenant_id: str, text: str
) -> dict[str, Any]:
    """解析记账文本 → 分录列表（借贷两行式：借X 金额 / 贷Y 金额）。

    支持格式示例：
      "借银行存款 5000 贷主营业务收入 5000"
      "借：管理费用 1200，贷：银行存款 1200"
    """
    accounts = resolve_account_codes(db, tenant_id)
    if not accounts:
        return {"error": "科目表为空，请先初始化标准科目"}

    # 提取（借/贷）+（科目）+（金额）三元组
    pattern = re.compile(
        r"(借|贷)[:：]?\s*([\u4e00-\u9fa5A-Za-z0-9·]+?)\s+([0-9]+(?:\.[0-9]+)?)"
    )
    matches = pattern.findall(text)
    if len(matches) < 2:
        return {"error": "无法解析，请按「借科目 金额 贷科目 金额」口述，例如：借银行存款 5000 贷主营业务收入 5000"}

    lines: list[dict[str, Any]] = []
    for side, name, amount in matches:
        hit = None
        for code, acct in accounts.items():
            if acct.name and acct.name in name or name in (acct.name or ""):
                hit = (code, acct)
                break
        if hit is None:
            hit = _match_account(name, accounts)
        if hit is None:
            return {"error": f"未识别科目：{name}（可用：{', '.join(sorted(accounts))}）"}
        code, acct = hit
        amount_f = float(amount)
        lines.append({
            "account_id": acct.id,
            "account_code": code,
            "debit_amount": amount_f if side == "借" else 0.0,
            "credit_amount": amount_f if side == "贷" else 0.0,
        })

    total_debit = sum(line["debit_amount"] for line in lines)
    total_credit = sum(line["credit_amount"] for line in lines)
    if abs(total_debit - total_credit) > 1e-6:
        return {"error": f"借贷不平衡：借方 {total_debit:.2f} ≠ 贷方 {total_credit:.2f}，请检查金额"}
    return {"lines": lines, "note": "解析成功，可直接过账"}
