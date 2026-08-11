"""企业级治理 API。"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from finpilot.api.deps import get_db_session, get_current_user, require_admin, tenant_of
from finpilot.services import enterprise

router=APIRouter(prefix="/enterprise",tags=["Enterprise"])

@router.get("/login-logs")
def login_logs(page:int=Query(1),page_size:int=Query(50),email:str="",success:Optional[str]=None,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    ok=None if success in (None,"") else str(success).lower() in ("1","true","yes")
    return {"code":0,"message":"ok","data":enterprise.list_login_logs(db,tenant_of(_),page,page_size,email,ok)}

@router.get("/cost-allocation")
def cost_alloc(dim:str=Query("user"),days:int=Query(30),_ :dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    if dim not in ("user","model","provider"): raise HTTPException(400,"dim 需为 user/model/provider")
    return {"code":0,"message":"ok","data":enterprise.cost_allocation(db,tenant_of(_),dim,days)}

class PwdPolicy(BaseModel):
    min_length:int=Field(8,ge=4); require_upper:bool=False; require_lower:bool=False; require_digit:bool=False; require_symbol:bool=False

@router.put("/password-policy")
def set_pwd(body:PwdPolicy,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    from finpilot.services.settings_reader import set_setting
    set_setting(db,"password_policy",body.model_dump(),"default")
    return {"code":0,"message":"ok","data":body.model_dump()}

@router.get("/password-policy")
def get_pwd(_:dict=Depends(get_current_user),db:Session=Depends(get_db_session)):
    from finpilot.services.settings_reader import get_setting
    raw=get_setting(db,"password_policy",None,"default")
    policy=dict(raw) if isinstance(raw,dict) else {}
    return {"code":0,"message":"ok","data":{**PwdPolicy(min_length=8).model_dump(),**policy}}


@router.get("/session-policy")
def sess_policy(_:dict=Depends(get_current_user),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":enterprise.get_session_policy(db,tenant_of(_))}

@router.put("/session-policy")
def set_sess_policy(body:dict,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    idle=int(body.get("idle_timeout_minutes",0) or 0)
    if idle<0: raise HTTPException(400,"idle_timeout_minutes 不能为负")
    return {"code":0,"message":"ok","data":enterprise.set_session_policy(db,idle,tenant_of(_))}

@router.get("/login-logs/export")
def export_logs(fmt:str="csv",_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(enterprise.export_login_logs(db,tenant_of(_),fmt))

@router.post("/users/me/export")
def export_me(current_user:dict=Depends(get_current_user),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":enterprise.export_user_data(db,str(current_user.get("user_id","")),str(current_user.get("tenant_id","default")))}

@router.post("/backup")
def backup(_:dict=Depends(require_admin)):
    data=enterprise.create_backup()
    if "error" in data: raise HTTPException(400,data["error"])
    return {"code":0,"message":"ok","data":data}

@router.get("/backup")
def list_bk(_:dict=Depends(require_admin)):
    return {"code":0,"message":"ok","data":enterprise.list_backups()}
