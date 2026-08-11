"""AI 安全红队 API。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from finpilot.api.deps import get_db_session, require_admin, tenant_of
from finpilot.services import security_redteam as srt

router=APIRouter(prefix="/security",tags=["AI Security"])

@router.get("/threat-cases")
def cases(threat_type:str="",_ :dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":srt.list_cases(db,tenant_of(_),threat_type)}

@router.post("/redteam/run")
def run(body:dict,_ :dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    data=srt.run_redteam(db,name=body.get("name","红队演练"),tenant_id=tenant_of(_),threat_type=body.get("threat_type","all"))
    return {"code":0,"message":"ok","data":data}

class CaseBody(BaseModel):
    name:str=Field(...,min_length=1); threat_type:str="prompt_injection"; payload:str=Field(...,min_length=1); severity:str="medium"; tags:str=""

@router.post("/threat-cases")
def add_case(body:CaseBody,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":srt.add_case(db,tenant_of(_),body.name,body.threat_type,body.payload,body.severity,body.tags)}

@router.delete("/threat-cases/{cid}")
def del_case(cid:str,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    if not srt.delete_case(db,cid,tenant_of(_)): raise HTTPException(404,"用例不存在")
    return {"code":0,"message":"ok","data":{"id":cid,"deleted":True}}

@router.get("/injection-rules")
def rules(_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":srt.list_rules(db,tenant_of(_))}

class RuleBody(BaseModel):
    name:str=Field(...,min_length=1); pattern:str=Field(...,min_length=1); weight:float=0.7; category:str="prompt_injection"; description:str=""

@router.post("/injection-rules")
def add_rule(body:RuleBody,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    import re
    try: return {"code":0,"message":"ok","data":srt.add_rule(db,tenant_of(_),body.name,body.pattern,body.weight,body.category,body.description)}
    except re.error as e: raise HTTPException(400,f"正则不合法: {e}")

@router.patch("/injection-rules/{rid}/toggle")
def toggle(rid:str,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    data=srt.toggle_rule(db,rid,tenant_of(_))
    if not data: raise HTTPException(404,"规则不存在")
    return {"code":0,"message":"ok","data":data}
