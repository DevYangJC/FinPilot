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
