"""插件系统 —— 目录扫描 + 动态 import + 工具热加载（通用智能体能力）。

插件目录默认 ~/.finpilot/plugins（可用 FINPILOT_PLUGIN_DIR 覆盖）。
插件 = 目录下 .py 文件，约定导出 register(registry) 或顶层用 @registry.register 注册工具。
"""
from __future__ import annotations
import importlib.util, logging, os, sys
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)

def default_plugin_dir() -> str:
    return os.getenv("FINPILOT_PLUGIN_DIR", os.path.expanduser("~/.finpilot/plugins"))

@dataclass
class PluginInfo:
    name: str; path: str; loaded: bool=False; registered_tools: list[str]=field(default_factory=list); error: str=""

def load_plugins(registry=None, plugin_dir=None):
    from finpilot.agent.tool_registry import tool_registry
    registry = registry or tool_registry
    plugin_dir = plugin_dir or default_plugin_dir()
    if not os.path.isdir(plugin_dir): return []
    infos=[]
    for fn in sorted(os.listdir(plugin_dir)):
        if not fn.endswith(".py") or fn.startswith("_"): continue
        name=fn[:-3]; path=os.path.join(plugin_dir,fn)
        info=PluginInfo(name=name,path=path)
        try:
            spec=importlib.util.spec_from_file_location(f"finpilot_plugin_{name}",path)
            if spec is None or spec.loader is None: info.error="无法解析插件"; infos.append(info); continue
            mod=importlib.util.module_from_spec(spec); sys.modules[spec.name]=mod
            before=set(registry.names()); spec.loader.exec_module(mod)
            register=getattr(mod,"register",None)
            if callable(register):
                try: register(registry)
                except Exception as e: info.error=f"register失败: {e}"; infos.append(info); continue
            after=set(registry.names())
            added=sorted(after-before)
            if not added: info.error="插件未注册任何工具"; infos.append(info); continue
            info.registered_tools=added; info.loaded=True
        except Exception as e:
            logger.warning("plugin_load_failed %s: %s", name, e)
            info.error=f"{type(e).__name__}: {e}"
        infos.append(info)
    return infos
