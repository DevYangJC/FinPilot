"""A2A 协议 —— Agent Card + JSON-RPC 任务（通用智能体互操作）。"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional

@dataclass
class JsonRpcRequest:
    method: str; params: dict; jsonrpc: str="2.0"; id: Optional[str]=None
    @classmethod
    def from_dict(cls,d): return cls(method=d.get("method",""),params=d.get("params",{}) or {},id=d.get("id"))
@dataclass
class JsonRpcResponse:
    result: Optional[Any]=None; error: Optional[dict]=None; jsonrpc: str="2.0"; id: Optional[str]=None
    def to_dict(self):
        out={"jsonrpc":self.jsonrpc,"id":self.id}
        if self.error is not None: out["error"]=self.error
        else: out["result"]=self.result
        return out

@dataclass
class A2ATask:
    id: str; status: str="submitted"; history: list=field(default_factory=list); artifacts: list=field(default_factory=list); message: str=""; error: Optional[dict]=None
    def to_dict(self):
        d={"id":self.id,"status":self.status,"history":self.history,"artifacts":self.artifacts}
        if self.message: d["message"]=self.message
        if self.error: d["error"]=self.error
        return d

def rpc_error(code,message,id=None): return JsonRpcResponse(error={"code":code,"message":message},id=id)
