"""文本处理算法层 —— 分词/关键词/摘要/去重/情感（通用智能体能力）。"""
from __future__ import annotations
import hashlib, html, re
from typing import Any, Optional

_STOPWORDS = set("的了在是和有就不都一个上也很到说要去你会着没有看好多自己么吧啊呢这那它她他我们你们他们这个那个什么怎么怎样公司企业财务数据报告分析分析显示显示根据我们请问一下帮帮忙可以可能应该需要如果那么而且并且但是所以因为对于关于以及或者已经正在当前情况结果结论".split())
_ZERO = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_FULL = {chr(0xFF01+i): chr(0x21+i) for i in range(94)}
_POS = {"好","增长","盈利","上升","优秀","成功","提升","改善","良好","高","正","利好","上涨","复苏","创新高","增长","稳定"}
_NEG = {"下降","亏损","下跌","恶化","差","失败","下滑","风险","危机","问题","担忧","负","利空","暴跌","违规","舞弊","损失","担忧"}

def _jieba():
    import jieba
    return jieba

def clean_text(text, keep_emoji=False):
    if not text: return ""
    text = re.sub(r"<[^>]+>"," ",text); text = html.unescape(text)
    text = _ZERO.sub("",text); text = text.translate(_FULL)
    if not keep_emoji: text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]"," ",text)
    return re.sub(r"\s+"," ",text).strip()

def segment(text):
    try: return [w for w in _jieba().lcut(clean_text(text)) if w.strip()]
    except Exception: return [w for w in re.findall(r"[\u4e00-\u9fa5A-Za-z0-9]+", text)]

def remove_stopwords(tokens):
    return [t for t in tokens if t not in _STOPWORDS and re.search(r"[A-Za-z0-9\u4e00-\u9fa5]",t)]

def extract_keywords(text, top_k=5, method="tfidf", with_weight=True):
    text = clean_text(text)
    if not text: return []
    try:
        from jieba import analyse
        pairs = analyse.textrank(text, topK=top_k, withWeight=with_weight) if method=="textrank" else analyse.extract_tags(text, topK=top_k, withWeight=with_weight)
    except Exception:
        tokens = remove_stopwords(segment(text))
        from collections import Counter
        pairs = [(w, c) for w,c in Counter(tokens).most_common(top_k)]
    if not with_weight: pairs = [(p,1.0) for p in pairs]
    return [{"keyword": str(k), "weight": round(float(w),4)} for k,w in pairs if k]

def summarize(text, max_sentences=5):
    text = clean_text(text)
    sentences = [s.strip() for s in re.split(r"[。！？!?；;\n]", text) if s.strip()]
    if not sentences: return text[:200]
    if len(sentences) <= max_sentences: return "。".join(sentences)
    kw = {k["keyword"] for k in extract_keywords(text, top_k=15)}
    scored = []
    for s in sentences:
        hit = sum(1 for w in remove_stopwords(segment(s)) if w in kw)
        scored.append((hit, s))
    top = [s for _,s in sorted(scored, key=lambda x:-x[0])[:max_sentences]]
    order = {s:i for i,s in enumerate(sentences)}
    top.sort(key=lambda s: order[s])
    return "。".join(top)

def md5_fingerprint(text): return hashlib.md5(clean_text(text).encode()).hexdigest()

def dedupe_exact(texts):
    seen, out = set(), []
    for t in texts:
        fp = md5_fingerprint(t)
        if fp not in seen: seen.add(fp); out.append(t)
    return out

def dedupe_similar(texts, threshold=0.85):
    items = [(t, set(segment(t))) for t in texts]
    kept, kept_sets = [], []
    for text, sh in items:
        if not sh: kept.append(text); continue
        dup = any(len(sh&ks)/len(sh|ks) >= threshold for ks in kept_sets)
        if not dup: kept.append(text); kept_sets.append(sh)
    return kept

def analyze_sentiment(text):
    tokens = remove_stopwords(segment(text))
    pos = sum(1 for t in tokens if t in _POS); neg = sum(1 for t in tokens if t in _NEG)
    if pos==neg==0: label,score="neutral",0.0
    elif pos>neg: label,score="positive",round(pos/(pos+neg),2)
    else: label,score="negative",round(-neg/(pos+neg),2)
    return {"label":label,"score":score,"positive_count":pos,"negative_count":neg}


# ---- 细化扩展：词频 / 分类 / 实体 / 简繁 ----
from collections import Counter

def word_frequency(text, top_k=10):
    """词频统计：返回 top-N 词语及出现次数。"""
    tokens = remove_stopwords(segment(text))
    return [{"word": w, "count": c} for w, c in Counter(tokens).most_common(top_k)]

_CATEGORY_RULES = {
    "财务": ["营收","利润","成本","资产","负债","财务","财报","净利润","毛利率","现金流","预算","税务","应收","应付","存货"],
    "市场": ["股价","行情","上涨","下跌","涨幅","跌幅","指数","成交","市值","北向","涨停","跌停"],
    "新闻": ["宣布","发布","报道","消息","称","表示","表示","据悉","据报道"],
    "技术": ["算法","模型","框架","代码","API","数据库","部署","架构","系统"],
    "日常": ["你好","谢谢","帮忙","请问","今天","天气","最近"],
}
def classify_text(text):
    """规则文本分类：返回分类 + 置信度。"""
    hits = {cat: sum(1 for kw in words if kw in text) for cat, words in _CATEGORY_RULES.items()}
    best, score = max(hits.items(), key=lambda x: x[1])
    if score == 0:
        return {"label": "通用", "confidence": 0.1, "scores": {}}
    total = sum(hits.values())
    return {"label": best, "confidence": round(score / total, 2), "scores": hits}

_ENTITY_PATTERNS = [
    ("金额", r"[\d,]+(?:\.\d+)?(?:万元|亿元|元|美元|欧元|日元|人民币)"),
    ("百分比", r"\d+(?:\.\d+)?%"),
    ("日期", r"\d{4}[-/年]\d{1,2}(?:[-/月]\d{1,2}日?)?"),
    ("股票代码", r"(?:6\d{5}|0\d{5}|3\d{5}|00\d{4})"),
    ("电话", r"1[3-9]\d{9}"),
]
def extract_entities(text):
    """实体抽取（正则）：金额/百分比/日期/代码/电话。"""
    result = {}
    for name, pat in _ENTITY_PATTERNS:
        m = re.findall(pat, text)
        if m:
            result[name] = list(dict.fromkeys(m))[:20]
    return result

_TC = str.maketrans("简体中文测试", "簡體中文測試")
def to_traditional(text):
    """简→繁（基础映射；完整需开放库）。"""
    return text.translate(_TC) if _TC else text
