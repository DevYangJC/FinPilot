"""通用工具 —— 数学计算 / 单位换算 / 日期计算（通用智能体高频能力）。"""
from __future__ import annotations
import ast
import datetime
import re
from .tool_registry import ToolContext, tool_registry

# 安全的算术求值（限制 AST 节点）
_ALLOWED = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd, ast.Mod, ast.FloorDiv)
def _safe_eval(expr: str) -> float:
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError(f"不支持的表达式元素: {type(node).__name__}")
    return float(eval(compile(tree, "<safe>", "eval"), {"__builtins__": {}}, {}))

@tool_registry.register(name="calculator", description="安全数学计算。参数 expr 为数学表达式，如 '3*(4+5)/2' 或 '(1200-1000)/1000*100'。支持 + - * / % ** 括号。", parameters_schema={"expr":"str,必填,数学表达式"}, tags=["tool","math"])
def calculator(ctx: ToolContext, **kw):
    expr = (kw.get("expr") or "").strip()
    if not expr: return {"error":"缺少参数: expr"}
    try: return {"expr": expr, "result": _safe_eval(expr)}
    except Exception as e: return {"error": f"表达式无效: {e}"}

_UNITS: dict[str, dict[str, float]] = {
    "length": {"m":1, "km":1000, "cm":0.01, "mm":0.001, "mi":1609.34, "ft":0.3048, "in":0.0254},
    "weight": {"kg":1, "g":0.001, "ton":1000, "lb":0.453592, "oz":0.0283495},
    "volume": {"l":1, "ml":0.001, "m3":1000, "gal":3.78541, "cup":0.24},
    "data": {"b":1, "kb":1024, "mb":1024**2, "gb":1024**3, "tb":1024**4},
}
@tool_registry.register(name="unit_convert", description="单位换算。参数 value 数值, from_unit 原单位, to_unit 目标单位, category 类别(可省略自动识别: length/weight/volume/data)。如 '/unit_convert 1000 mb gb'。", parameters_schema={"value":"float,必填,数值","from_unit":"str,必填,原单位","to_unit":"str,必填,目标单位","category":"str,可选,length/weight/volume/data"}, tags=["tool","convert"])
def unit_convert(ctx: ToolContext, **kw):
    raw_v = kw.get("value")
    try: value = float(raw_v) if raw_v is not None else 0.0
    except (TypeError, ValueError): return {"error":"value 需为数字"}
    fu = str(kw.get("from_unit") or "").lower(); tu = str(kw.get("to_unit") or "").lower()
    cat = str(kw.get("category") or "").lower()
    if not cat:
        for c, units in _UNITS.items():
            if fu in units and tu in units: cat = c; break
    if not cat or cat not in _UNITS: return {"error": "无法识别单位类别（支持 length/weight/volume/data）"}
    u: dict[str, float] = _UNITS[cat]
    if fu not in u or tu not in u: return {"error": f"单位不属于 {cat} 类别"}
    result = value * u[fu] / u[tu]
    return {"value": value, "from_unit": fu, "to_unit": tu, "category": cat, "result": round(result, 6)}

@tool_registry.register(name="date_calc", description="日期计算。参数 expr 形如 '2024-06-30 + 30d' / '2024-06-30 - 3m' / 'today + 7d'（d=天,m=月,y=年）。返回结果日期与天数差。", parameters_schema={"expr":"str,必填,日期表达式"}, tags=["tool","date"])
def date_calc(ctx: ToolContext, **kw):
    expr = (kw.get("expr") or "").strip()
    if not expr: return {"error":"缺少参数: expr"}
    m = re.match(r"^(today|\d{4}-\d{1,2}-\d{1,2})\s*([+-])\s*(\d+)([dmy])$", expr)
    if not m: return {"error":"格式应为 'today + 7d' 或 '2024-06-30 - 3m'"}
    base = datetime.date.today() if m.group(1)=="today" else datetime.date.fromisoformat(m.group(1))
    n = int(m.group(3)); unit = m.group(4)
    if unit=="d": delta = datetime.timedelta(days=n)
    elif unit=="m":
        y = base.year + (base.month - 1 + (n if m.group(2)=="+" else -n)) // 12
        mo = (base.month - 1 + (n if m.group(2)=="+" else -n)) % 12 + 1
        import calendar; d = min(base.day, calendar.monthrange(y, mo)[1])
        delta = datetime.date(y, mo, d) - base
    else: delta = datetime.timedelta(days=365*n)
    result = base + delta if m.group(2)=="+" else base - delta
    return {"expr": expr, "result": result.isoformat(), "days_diff": abs((result - base).days)}
