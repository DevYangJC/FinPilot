"""数据治理 API。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from finpilot.api.deps import get_db_session, require_admin, tenant_of
from finpilot.services import data_governance as dg

router=APIRouter(prefix="/assets",tags=["Data Governance"])

class AssetBody(BaseModel):
    name:str=Field(...,min_length=1); asset_type:str="dataset"; classification:str="internal"; tags:str=""; source:str=""; owner:str=""

@router.get("")
def list(search:str="",asset_type:str="",_ :dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":dg.list_assets(db,tenant_of(_),search,asset_type)}


@router.get("/overview")
def overview(_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":dg.governance_overview(db,tenant_of(_))}


@router.get("/classifications")
def classes(_:dict=Depends(require_admin)):
    return {"code":0,"message":"ok","data":dg.CLASSIFICATIONS}

@router.get("/asset-types")
def types(_:dict=Depends(require_admin)):
    return {"code":0,"message":"ok","data":dg.ASSET_TYPES}

@router.post("")
def create(body:AssetBody,_ :dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    return {"code":0,"message":"ok","data":dg.register_asset(db,tenant_id=tenant_of(_),name=body.name,asset_type=body.asset_type,classification=body.classification,tags=body.tags,source=body.source,owner=body.owner)}

@router.get("/{asset_id}")
def detail(asset_id:str,_:dict=Depends(require_admin),db:Session=Depends(get_db_session)):
    from fastapi import HTTPException
    data=dg.get_asset(db,asset_id,tenant_of(_))
    if not data: raise HTTPException(404,"资产不存在")
    return {"code":0,"message":"ok","data":data}
