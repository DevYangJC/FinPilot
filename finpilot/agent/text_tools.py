"""文本处理 agent 工具 —— 关键词/摘要/去重/情感。"""
from __future__ import annotations
from typing import Any
from .tool_registry import ToolContext, tool_registry

@tool_registry.register(name="extract_keywords", description="从文本提取关键词(top-N带权重)。参数 text 原文, top_k 数量(默认5), method tfidf|textrank。", parameters_schema={"text":"str,必填,待提取文本","top_k":"int,可选,默认5","method":"str,可选,tfidf|textrank"}, tags=["text","nlp"])
def extract_keywords(ctx: ToolContext, **kw):
    from finpilot.services.text_processing import extract_keywords as _k
    text=kw.get("text") or ""
    if not text.strip(): return {"error":"缺少参数: text"}
    try:
        r=_k(text, top_k=int(kw.get("top_k") or 5), method=(kw.get("method") or "tfidf").lower())
    except Exception as e: return {"error":f"提取失败: {e}"}
    return {"keywords":r,"count":len(r)}

@tool_registry.register(name="summarize_text", description="生成文本摘要(提取式)。参数 text 原文, max_sentences 最大句数(默认5)。", parameters_schema={"text":"str,必填,待摘要文本","max_sentences":"int,可选,默认5"}, tags=["text","nlp"])
def summarize_text(ctx: ToolContext, **kw):
    from finpilot.services.text_processing import summarize
    text=kw.get("text") or ""
    if not text.strip(): return {"error":"缺少参数: text"}
    try:
        s=summarize(text, max_sentences=int(kw.get("max_sentences") or 5))
    except Exception as e: return {"error":f"摘要失败: {e}"}
    return {"summary":s,"length":len(s)}

@tool_registry.register(name="dedupe_texts", description="文本去重(exact精确/近似)。参数 texts 列表, exact bool(默认true), threshold 相似度(默认0.85)。", parameters_schema={"texts":"list,必填,待去重文本列表","exact":"bool,可选,默认true","threshold":"float,可选,默认0.85"}, tags=["text","nlp"])
def dedupe_texts(ctx: ToolContext, **kw):
    from finpilot.services.text_processing import dedupe_exact, dedupe_similar
    texts=kw.get("texts")
    if not isinstance(texts,list) or not texts: return {"error":"缺少参数: texts(非空列表)"}
    texts=[str(t) for t in texts]
    exact=str(kw.get("exact","true")).lower() in ("1","true","yes")
    try:
        r=dedupe_exact(texts) if exact else dedupe_similar(texts, float(kw.get("threshold",0.85)))
    except Exception as e: return {"error":f"去重失败: {e}"}
    return {"result":r,"input_count":len(texts),"output_count":len(r)}

@tool_registry.register(name="analyze_sentiment", description="情感/语气分析，返回 positive/neutral/negative 与情感得分。参数 text 待分析文本。", parameters_schema={"text":"str,必填,待分析文本"}, tags=["text","nlp"])
def analyze_sentiment(ctx: ToolContext, **kw):
    from finpilot.services.text_processing import analyze_sentiment as _s
    text=kw.get("text") or ""
    if not text.strip(): return {"error":"缺少参数: text"}
    try: return _s(text)
    except Exception as e: return {"error":f"情感分析失败: {e}"}
