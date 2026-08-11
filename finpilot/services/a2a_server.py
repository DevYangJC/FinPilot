"""A2A 服务器 —— 处理 tasks/send|get|cancel。"""
from __future__ import annotations
import logging, threading, uuid
from typing import Any, Optional
from finpilot.a2a import A2ATask, JsonRpcRequest, JsonRpcResponse, rpc_error

logger=logging.getLogger(__name__)

class A2AServer:
    def __init__(self): self._tasks={}; self._lock=threading.Lock()
    def handle(self, req: JsonRpcRequest, tenant_id="default") -> JsonRpcResponse:
        m, p = req.method, req.params or {}
        if m=="tasks/send": return self._send(p,tenant_id,req.id)
        if m=="tasks/get": return self._get(p,req.id)
        if m=="tasks/cancel": return self._cancel(p,req.id)
        return rpc_error(-32601,f"Method not found: {m}",req.id)
    def _send(self,p,tenant_id,rid):
        msg=p.get("message") or {}
        text=msg.get("parts",[{}])[0].get("text","") if isinstance(msg,dict) else str(msg)
        if not text.strip(): return rpc_error(-32602,"message.text 不能为空",rid)
        tid=str(uuid.uuid4()); task=A2ATask(id=tid,status="submitted",history=[{"role":"user","parts":[{"text":text}]}])
        with self._lock: self._tasks[tid]=task
        threading.Thread(target=self._run,args=(tid,text,tenant_id,p.get("agent_type")),daemon=True).start()
        return JsonRpcResponse(result=task.to_dict(),id=rid)
    def _run(self,tid,question,tenant_id,agent_type):
        task=self._tasks.get(tid)
        if task is None: return
        task.status="working"
        try:
            from finpilot.agent.graph import run_agent
            from finpilot.database.connection import SessionLocal
            with SessionLocal() as db:
                r=run_agent(question,tenant_id=tenant_id,db=db,agent_config=type("_AC",(),{"agent_type":agent_type or "react","model_id":None})())
            task.status="completed"; task.message=str(r.get("answer","")); task.artifacts=[{"name":"answer","artifact":{"kind":"text","text":task.message}}]
        except Exception as e:
            task.status="failed"; task.error={"code":-1,"message":str(e)}
    def _get(self,p,rid):
        t=self._tasks.get(p.get("id"))
        if t is None: return rpc_error(-32000,f"task not found: {p.get('id')}",rid)
        return JsonRpcResponse(result=t.to_dict(),id=rid)
    def _cancel(self,p,rid):
        t=self._tasks.get(p.get("id"))
        if t is None: return rpc_error(-32000,f"task not found: {p.get('id')}",rid)
        if t.status not in ("completed","failed","canceled"): t.status="canceled"
        return JsonRpcResponse(result=t.to_dict(),id=rid)

a2a_server=A2AServer()
