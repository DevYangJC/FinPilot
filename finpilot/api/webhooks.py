"""Webhook 触发与管理 API。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from finpilot.api.deps import get_db_session, require_admin, tenant_of
from finpilot.services import webhook_service

router=APIRouter(prefix="/webhooks",tags=["Webhooks"])

class CreateBody(BaseModel):
    name:str=Field(...,min_length=1); question_template:str=Field("{payload}"); agent_type:str="react"; callback_url:str=""

@router.post("")
def create(body:CreateBody,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":webhook_service.create_trigger(db,name=body.name,tenant_id=tenant_of(_),question_template=body.question_template,agent_type=body.agent_type,callback_url=body.callback_url)}

@router.get("")
def list(_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":webhook_service.list_triggers(db,tenant_of(_))}

@router.delete("/{tid}")
def delete(tid:str,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    if not webhook_service.delete_trigger(db,tid): raise HTTPException(404,"触发器不存在")
    return {"code":0,"message":"ok","data":{"id":tid,"deleted":True}}

@router.post("/{tid}/fire")
def fire(tid:str,payload:Any=None,x_webhook_secret:str|None=Header(default=None),db:Session=Depends(get_db_session)):
    t=webhook_service.get_trigger(db,tid)
    if not t: raise HTTPException(404,"触发器不存在")
    if not t["is_active"]: raise HTTPException(403,"已停用")
    if not x_webhook_secret or x_webhook_secret!=t["secret"]: raise HTTPException(401,"secret 无效")
    return {"code":0,"message":"ok","data":webhook_service.fire(db,t,payload,t["tenant_id"])}
