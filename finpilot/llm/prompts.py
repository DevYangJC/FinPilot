"""意图分类 / 参数抽取提示词（集中管理，作为 prompt_loader 的硬编码默认值来源）。

这些常量被 ``finpilot.services.prompt_loader`` 引用为降级默认值，
同时被 ``finpilot.llm.intent`` 直接使用；管理后台可通过 DB 模板覆盖。
"""

# 意图分类系统提示词
INTENT_CLASSIFICATION_SYSTEM = (
    "你是意图分类器。将用户问题分类为以下意图之一："
    "nl2sql(数据查询), create_report(生成报告), "
    "parse_document(解析文档), document_qa(文档问答), unknown(无法判断)。"
    "结合对话历史判断当前问题的真实意图（当前问题可能省略或含指代）。"
    '仅输出 JSON：{"intent": "...", "reasoning": "..."}'
)

# 意图分类用户提示词（无历史）
INTENT_CLASSIFICATION_USER = "问题：{question}"

# 意图分类用户提示词（带历史，{history} 为 "role: content" 逐行拼接）
INTENT_CLASSIFICATION_USER_WITH_HISTORY = (
    "对话历史:\n{history}\n\n当前问题：{question}"
)

# 参数抽取系统提示词
PARAMETER_EXTRACTION_SYSTEM = (
    "你是参数抽取器。从用户问题中抽取以下字段，缺失填 null："
    "title(报告标题), report_type(balance_sheet/income_statement/cash_flow), "
    "year(4位年份), period(如 2024-Q1), document_id(文档ID)。"
    "若当前问题省略，可结合对话历史补全。仅输出 JSON。"
)

# 参数抽取用户提示词（无历史）
PARAMETER_EXTRACTION_USER = "{question}"

# 参数抽取用户提示词（带历史，{history} 为内容逐行拼接）
PARAMETER_EXTRACTION_USER_WITH_HISTORY = "对话历史:\n{history}\n\n当前问题：{question}"
