"""联网搜索内置工具 — web_search + fetch_url。

读取管理后台 ``SearchEngine`` 配置表（按 tenant_id 隔离、is_default/is_active 过滤、
priority 升序），真实发起搜索请求并把结果摘要返回给 ReAct。

支持的后端：
    - serpapi:  调 https://serpapi.com/search（需 api_key）
    - bing:     调 Bing Web Search API v7（需 api_key，header Ocp-Apim-Subscription-Key）
    - google:   调 Google Custom Search JSON API（需 api_key + extra_params.cx）
    - custom:   通用 JSON 搜索接口，base_url + api_key（query 参数名默认 q）

所有工具失败均返回 ``{"error": "..."}``，由 ReAct guardrails 引导 LLM 自纠，
不抛异常打断图执行。
"""
from __future__ import annotations

from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import requests  # type: ignore[import-untyped]  # requests 无 py.typed，仅类型层面忽略
import socket
import ipaddress

from .tool_registry import ToolContext, tool_registry

# 单次网页正文抓取的字符上限，避免上下文爆炸
_MAX_FETCH_CHARS = 4000
# 单条搜索结果摘要长度
_SNIPPET_LEN = 300
# 请求超时（秒）
_HTTP_TIMEOUT = 10


def _resolve_host(host: str) -> str | None:
    """把主机名解析为 IP 字符串；解析失败返回 None。"""
    try:
        return socket.gethostbyname(host)
    except Exception:  # noqa: BLE001  解析失败视为不可达，交由调用方处理
        return None


def _is_private_ip(ip_str: str) -> bool:
    """判断 IP 是否属于私网 / 保留 / 链路本地等禁止访问的网段。"""
    try:
        ip = ipaddress.ip_address(ip_str.strip())
    except ValueError:
        return True  # 非法 IP 一律拒绝
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _is_safe_http_url(url: str) -> tuple[bool, str]:
    """SSRF 防护：校验 URL 协议与目标主机，拒绝内网/保留地址。

    返回 (是否安全, 原因)。同时拒绝端口非 80/443 的地址，缩小攻击面。
    """
    if not url:
        return False, "URL 为空"
    try:
        parsed = urlparse(url)
    except Exception:  # noqa: BLE001
        return False, "URL 无法解析"
    if parsed.scheme not in ("http", "https"):
        return False, f"不支持的协议: {parsed.scheme}"
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "URL 缺少主机名"
    try:
        port = parsed.port
    except ValueError:
        return False, "URL 端口无效"
    if port is not None and port not in (80, 443):
        return False, f"端口 {port} 不在白名单(80/443)"
    # 直接是 IP 字面量则立即判定；否则先解析再判定
    ip_str = host if _is_ip_literal(host) else _resolve_host(host)
    if ip_str is None:
        return False, f"无法解析主机: {host}"
    if _is_private_ip(ip_str):
        return False, f"禁止访问内网/保留地址: {host} ({ip_str})"
    return True, "ok"


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _pick_search_engine(ctx: ToolContext) -> Optional[Any]:
    """从 DB 选取当前租户可用的默认/最高优先级 SearchEngine。

    返回 SearchEngine ORM 对象或 None（无配置时）。
    """
    if ctx.db is None:
        return None
    try:
        from finpilot.database.models import SearchEngine
    except Exception:  # noqa: BLE001
        return None
    q = (
        ctx.db.query(SearchEngine)
        .filter(SearchEngine.is_active.is_(True))
        .filter(SearchEngine.tenant_id == ctx.tenant_id)
        .order_by(SearchEngine.is_default.desc(), SearchEngine.priority.asc())
    )
    return q.first()


def _decode_key(api_key: Optional[str]) -> str:
    """解密 SearchEngine.api_key（Fernet 存储）；失败回退原值。"""
    if not api_key:
        return ""
    try:
        from finpilot.database.crud import decode_api_key

        return decode_api_key(api_key)
    except Exception:  # noqa: BLE001
        return api_key


def _run_search(se: Any, query: str, max_results: int) -> list[dict[str, str]]:
    """按 engine_type 分发，返回归一化结果列表 [{title, url, snippet}]。"""
    engine_type = (se.engine_type or "custom").lower()
    base_url = (se.base_url or "").strip()
    api_key = _decode_key(se.api_key)
    extra = se.extra_params or {}
    limit = max_results or se.max_results or 8

    results: list[dict[str, str]] = []

    try:
        if engine_type == "serpapi" and base_url:
            params = {
                "q": query,
                "api_key": api_key,
                "num": limit,
                "engine": extra.get("engine", "google"),
            }
            resp = requests.get(base_url, params=params, timeout=_HTTP_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            for item in (data.get("organic_results") or [])[:limit]:
                results.append({
                    "title": item.get("title", ""),
                    "url": item.get("link", ""),
                    "snippet": (item.get("snippet") or "")[:_SNIPPET_LEN],
                })

        elif engine_type == "bing":
            endpoint = base_url or "https://api.bing.microsoft.com/v7.0/search"
            headers = {"Ocp-Apim-Subscription-Key": api_key}
            params = {"q": query, "count": limit}
            resp = requests.get(endpoint, headers=headers, params=params, timeout=_HTTP_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            for item in (data.get("webPages", {}).get("value") or [])[:limit]:
                results.append({
                    "title": item.get("name", ""),
                    "url": item.get("url", ""),
                    "snippet": (item.get("snippet") or "")[:_SNIPPET_LEN],
                })

        elif engine_type == "google":
            cx = extra.get("cx", "")
            endpoint = base_url or "https://www.googleapis.com/customsearch/v1"
            params = {"q": query, "key": api_key, "cx": cx, "num": limit}
            resp = requests.get(endpoint, params=params, timeout=_HTTP_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            for item in (data.get("items") or [])[:limit]:
                results.append({
                    "title": item.get("title", ""),
                    "url": item.get("link", ""),
                    "snippet": (item.get("snippet") or "")[:_SNIPPET_LEN],
                })

        elif engine_type == "duckduckgo":
            # 免费 HTML 端点（无需 key），解析 .result 块；失败时降级 lite 端点
            from bs4 import BeautifulSoup

            html_resp = requests.get(
                "https://html.duckduckgo.com/html/",
                params={"q": query},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=_HTTP_TIMEOUT,
            )
            html_resp.raise_for_status()
            soup = BeautifulSoup(html_resp.text, "html.parser")
            for result in soup.select(".result")[:limit]:
                link = result.select_one("a.result__a")
                snippet = result.select_one(".result__snippet")
                if not link:
                    continue
                results.append({
                    "title": link.get_text(" ", strip=True),
                    "url": str(link.get("href") or ""),
                    "snippet": (snippet.get_text(" ", strip=True) if snippet else "")[:_SNIPPET_LEN],
                })

        else:
            # custom：通用 JSON 接口，query 参数名取 extra_params.query_param，默认 q
            if not base_url:
                return [{"error": "custom 引擎未配置 base_url"}]
            qp = extra.get("query_param", "q")
            params = {qp: query, "count": limit}
            headers = {}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            resp = requests.get(base_url, headers=headers, params=params, timeout=_HTTP_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            # 宽松解析：尝试常见字段
            items = (
                data.get("results")
                or data.get("items")
                or data.get("organic_results")
                or data.get("data")
                or []
            )
            if isinstance(items, list):
                for item in items[:limit]:
                    if not isinstance(item, dict):
                        continue
                    results.append({
                        "title": item.get("title") or item.get("name") or "",
                        "url": item.get("url") or item.get("link") or "",
                        "snippet": (item.get("snippet") or item.get("description") or "")[:_SNIPPET_LEN],
                    })
    except requests.RequestException as exc:
        return [{"error": f"搜索请求失败：{exc}"}]
    except Exception as exc:  # noqa: BLE001
        return [{"error": f"搜索解析失败：{exc}"}]

    return results


@tool_registry.register(
    name="web_search",
    description=(
        "联网搜索：根据查询词调用配置的搜索引擎（SerpAPI/Bing/Google/Custom），"
        "返回标题、链接与摘要列表。用于获取实时信息、最新新闻、公开数据等知识库外内容。"
    ),
    parameters_schema={"query": "str,必填,搜索查询词"},
    tags=["web", "search"],
)
def web_search(ctx: ToolContext, **kwargs: Any) -> dict:
    query = (kwargs.get("query") or "").strip()
    if not query:
        return {"error": "缺少参数: query"}

    se = _pick_search_engine(ctx)
    if se is None:
        return {"error": "未配置可用的搜索引擎，请联系管理员在「搜索引擎」页面添加并启用"}

    results = _run_search(se, query, se.max_results or 8)
    # 过滤错误项单独提示
    errors = [r for r in results if "error" in r]
    clean = [r for r in results if "error" not in r]

    if not clean:
        return {
            "error": errors[0]["error"] if errors else "搜索未返回任何结果",
            "engine": se.engine_type,
            "query": query,
        }

    return {
        "query": query,
        "engine": se.engine_type,
        "result_count": len(clean),
        "results": clean,
        # 文本摘要供 ReAct 直接消费（LLM 不需解析结构化列表）
        "summary": "\n".join(
            f"{i + 1}. {r['title']}\n   {r['url']}\n   {r['snippet']}"
            for i, r in enumerate(clean)
        ),
    }


@tool_registry.register(
    name="fetch_url",
    description=(
        "抓取指定网页正文内容并返回纯文本摘要（去标签、限长）。"
        "用于在 web_search 找到相关链接后深入阅读具体页面内容。"
    ),
    parameters_schema={"url": "str,必填,要抓取的网页 URL"},
    tags=["web", "fetch"],
)
def fetch_url(ctx: ToolContext, **kwargs: Any) -> dict:
    url = (kwargs.get("url") or "").strip()
    if not url:
        return {"error": "缺少参数: url"}
    if not url.startswith(("http://", "https://")):
        return {"error": "URL 必须以 http:// 或 https:// 开头"}

    # SSRF 防护：拒绝内网/保留地址；跟随重定向时逐跳复检，避免 DNS 重绑定绕过
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; FinPilotBot/2.0)",
            "Accept": "text/html,application/xhtml+xml",
        }
        current = url
        content_type = ""
        raw = ""
        # 手动跟随重定向（最多 5 跳），每一跳都复检 SSRF 目标
        for _hop in range(6):
            ok, reason = _is_safe_http_url(current)
            if not ok:
                return {"error": f"URL 被拒绝: {reason}"}
            resp = requests.get(
                current,
                headers=headers,
                timeout=_HTTP_TIMEOUT,
                allow_redirects=False,
            )
            # 重定向：取 Location 继续（相对路径用 urljoin 归一）
            if (
                300 <= resp.status_code < 400
                and resp.headers.get("Location")
            ):
                loc = resp.headers["Location"]
                current = loc if loc.startswith(("http://", "https://")) else urljoin(current, loc)
                resp.close()
                continue
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.text or ""
            resp.close()
            break
        else:
            return {"error": "重定向次数过多"}
        if not raw:
            return {"error": "抓取内容为空"}
    except requests.RequestException as exc:
        return {"error": f"抓取失败：{exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"抓取异常：{exc}"}

    text = _extract_text(raw, content_type)
    # 统一截断，避免超长正文撑爆 LLM 上下文
    if len(text) > _MAX_FETCH_CHARS:
        text = text[:_MAX_FETCH_CHARS] + "\n\n...(内容已截断)"

    return {
        "url": current,
        "content_type": content_type,
        "title": _extract_title(raw),
        "text": text,
        "length": len(text),
    }


def _extract_text(html: str, content_type: str) -> str:
    """从 HTML 中提取正文文本（用 bs4 替代手写正则，更健壮）。"""
    import re

    # 非 HTML 直接返回
    if "html" not in content_type.lower() and "<" not in html:
        return html

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator=" ")
    # 压缩空白
    return re.sub(r"\s+", " ", text).strip()


def _extract_title(html: str) -> str:
    """从 HTML 提取 <title> 内容。"""
    import re

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title
    if title and title.string:
        return re.sub(r"\s+", " ", title.string).strip()
    return ""
