"""统一错误码体系 —— 三段式错误消息 + BusinessError。

通用智能体平台应有能力：错误码 / 用户话 + 错误码 + 排查文档链接 / 内部隔离。
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Optional

@dataclass(frozen=True)
class ErrorCode:
    code: str
    module: str
    http_status: int
    message: str

_ERROR_BASE = "https://github.com/weed33834/FinPilot/blob/main/docs/error-codes.md#"

ERROR_CODES: list[ErrorCode] = [
    ErrorCode("E-AUTH-1001","AUTH",401,"登录失败，邮箱或密码错误。"),
    ErrorCode("E-AUTH-1002","AUTH",401,"会话已过期，请重新登录。"),
    ErrorCode("E-PERM-2001","PERM",403,"您没有执行该操作的权限。"),
    ErrorCode("E-VALID-3001","VALID",422,"请求参数不合法：{detail}"),
    ErrorCode("E-LLM-1001","LLM",503,"模型服务暂不可用：{detail}"),
    ErrorCode("E-LLM-1003","LLM",400,"未配置可用的 LLM 供应商或 API Key。"),
    ErrorCode("E-TOOL-5001","TOOL",500,"工具执行失败：{detail}"),
    ErrorCode("E-RAG-6001","RAG",404,"未找到相关文档内容。"),
    ErrorCode("E-TASK-7001","TASK",404,"任务不存在。"),
    ErrorCode("E-SYS-8001","SYS",500,"服务器内部错误，请联系管理员。"),
    ErrorCode("E-NET-9001","NET",504,"网络请求超时，请检查网络后重试。"),
]
_ERROR_MAP = {e.code: e for e in ERROR_CODES}

def get_error_code(code: str) -> Optional[ErrorCode]:
    return _ERROR_MAP.get(code)

def error_message(ec: ErrorCode, detail: str = "") -> str:
    msg = ec.message.format(detail=detail) if detail else ec.message.replace("{detail}","")
    return f"{msg}（错误码 {ec.code}）。查看排查指南：{_ERROR_BASE}{ec.code.lower()}"

class BusinessError(Exception):
    def __init__(self, ec: ErrorCode, detail: str = "", http_status: Optional[int] = None, extra: Optional[dict] = None):
        super().__init__(ec.message)
        self.error_code, self.detail = ec, detail
        self.http_status = http_status or ec.http_status
        self.extra = extra or {}
    def to_response(self) -> dict:
        return {"code": -1, "message": error_message(self.error_code, self.detail),
                "error": {"code": self.error_code.code, "http_status": self.http_status, "detail": self.detail, **self.extra}, "data": None}
