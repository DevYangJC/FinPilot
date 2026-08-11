"""插件管理 API。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends
from finpilot.api.deps import require_admin
from finpilot.plugins import default_plugin_dir, load_plugins, PluginInfo

router=APIRouter(prefix="/plugins",tags=["Plugins"])

@router.get("")
def list(_:dict=Depends(require_admin)):
    return {"code":0,"message":"ok","data":{"dir":default_plugin_dir()}}

@router.post("/load")
def load(_:dict=Depends(require_admin)):
    infos=load_plugins()
    return {"code":0,"message":"ok","data":{"dir":default_plugin_dir(),
            "loaded":[{"name":i.name,"tools":i.registered_tools} for i in infos if i.loaded],
            "failed":[{"name":i.name,"error":i.error} for i in infos if not i.loaded]}}
