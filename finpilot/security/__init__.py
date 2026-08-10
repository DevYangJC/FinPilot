"""finpilot security package.

- pii:       PII masking (regex, zero-dependency) — 用于审计日志脱敏
- injection: prompt-injection protection (rule edition, optional promptshield upgrade)
- audit:     audit logging (best-effort SQLite writes)
- guard:     unified facade mounted around LLMClient calls
"""

from .pii import mask_pii, has_pii, detect_pii
from .injection import injection_guard, InjectionGuard, InjectionResult
from .audit import record_event
from .guard import guard_llm_call, InjectionBlockedError

__all__ = [
    "mask_pii",
    "has_pii",
    "detect_pii",
    "injection_guard",
    "InjectionGuard",
    "InjectionResult",
    "record_event",
    "guard_llm_call",
    "InjectionBlockedError",
]
