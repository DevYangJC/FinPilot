"""运行时系统设置读取器 — 带 TTL 缓存，供限流/会话/上传等消费点读取。

与 ``finpilot.api.system_settings``（管理端 CRUD）分离：本模块只读，
供运行时代码（documents 上传限制、agent 历史条数、限流、会话 TTL 等）消费，
让管理后台的"系统设置"真正影响运行时行为。
"""
from __future__ import annotations

import time
from typing import Any

from sqlalchemy.orm import Session

from finpilot.database.models import SystemSetting

_CACHE: dict[tuple[str, str], tuple[float, Any]] = {}
_CACHE_TTL = 30.0  # 秒；管理端保存设置后调用 invalidate_cache 立即失效

# 与 system_settings._DEFAULT_SETTINGS 保持一致的运行时默认值
_DEFAULTS: dict[str, Any] = {
    "max_conversation_history": 20,
    "session_timeout_minutes": 10080,
    "rate_limit_per_minute": 100,
    "max_file_upload_mb": 50,
    "enable_telemetry": False,
    "sandbox_mode": "disabled",
}

_INT_KEYS = {
    "max_conversation_history",
    "session_timeout_minutes",
    "rate_limit_per_minute",
    "max_file_upload_mb",
}
_BOOL_KEYS = {"enable_telemetry"}


def invalidate_cache() -> None:
    """清除缓存（管理后台保存设置后调用）。"""
    _CACHE.clear()


def _read_all(db: Session, tenant_id: str) -> dict[str, Any]:
    rows = db.query(SystemSetting).filter(SystemSetting.tenant_id == tenant_id).all()
    out: dict[str, Any] = {}
    for r in rows:
        if r.key in _INT_KEYS:
            try:
                out[r.key] = int(r.value or 0)
            except (TypeError, ValueError):
                continue
        elif r.key in _BOOL_KEYS:
            out[r.key] = str(r.value).lower() in ("1", "true", "yes")
        else:
            out[r.key] = r.value
    return out


def get_setting(
    db: Session | None,
    key: str,
    default: Any = None,
    tenant_id: str = "default",
) -> Any:
    """读取系统设置；DB 不可用或未配置时返回默认值。"""
    cache_key = (tenant_id, key)
    now = time.monotonic()
    cached = _CACHE.get(cache_key)
    if cached and now - cached[0] < _CACHE_TTL:
        return cached[1]
    val: Any = _DEFAULTS.get(key, default)
    if db is not None:
        try:
            all_settings = _read_all(db, tenant_id)
            if key in all_settings:
                val = all_settings[key]
        except Exception:  # noqa: BLE001
            pass
    _CACHE[cache_key] = (now, val)
    return val


def set_setting(db: Session, key: str, value: Any, tenant_id: str = "default") -> None:
    """写入/更新系统设置（upsert），并清除对应缓存。"""
    row = (
        db.query(SystemSetting)
        .filter(SystemSetting.tenant_id == tenant_id, SystemSetting.key == key)
        .first()
    )
    if row is None:
        row = SystemSetting(tenant_id=tenant_id, key=key, value=str(value))
        db.add(row)
    else:
        row.value = str(value)
    db.commit()
    _CACHE.pop((tenant_id, key), None)
