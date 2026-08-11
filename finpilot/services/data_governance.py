"""数据治理 —— 数据资产目录 + 质量评分（通用数据能力）。"""
from __future__ import annotations
import logging, uuid
from typing import Any, Optional
from sqlalchemy import text

logger=logging.getLogger(__name__)
_DDL="""CREATE TABLE IF NOT EXISTS data_assets (
  id VARCHAR(100) PRIMARY KEY, tenant_id VARCHAR(100) DEFAULT 'default', name VARCHAR(255),
  asset_type VARCHAR(64) DEFAULT 'dataset', source VARCHAR(255), owner VARCHAR(255), classification VARCHAR(16) DEFAULT 'internal',
  tags VARCHAR(255), quality_score REAL DEFAULT 0, lifecycle_state VARCHAR(16) DEFAULT 'ready',
  ref_type VARCHAR(32), ref_id VARCHAR(64), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);"""
def _ensure(db):
    for s in _DDL.split(";"):
        if s.strip(): db.execute(text(s))
    db.commit()
def register_asset(db, *, tenant_id, name, asset_type="dataset", classification="internal", tags="", source="", owner=""):
    _ensure(db); aid=str(uuid.uuid4())
    db.execute(text("INSERT INTO data_assets (id,tenant_id,name,asset_type,classification,tags,source,owner) VALUES (:id,:t,:n,:ty,:c,:g,:s,:o)"),
               {"id":aid,"t":tenant_id,"n":name,"ty":asset_type,"c":classification,"g":tags,"s":source,"o":owner}); db.commit()
    return {"id":aid,"name":name,"asset_type":asset_type,"classification":classification,"tags":tags}
def list_assets(db, tenant_id="default", search="", asset_type="", page=1, page_size=50):
    _ensure(db); w=["tenant_id=:t"]; p={"t":tenant_id}
    if search: w.append("(name LIKE :s OR tags LIKE :s)"); p["s"]=f"%{search}%"
    if asset_type: w.append("asset_type=:ty"); p["ty"]=asset_type
    total=db.execute(text(f"SELECT COUNT(*) FROM data_assets WHERE {' AND '.join(w)}"),p).scalar() or 0
    rows=db.execute(text(f"SELECT id,name,asset_type,classification,tags,quality_score,source FROM data_assets WHERE {' AND '.join(w)} ORDER BY created_at DESC LIMIT :l OFFSET :o"),{**p,"l":page_size,"o":(page-1)*page_size}).fetchall()
    return {"total":total,"items":[{"id":r[0],"name":r[1],"asset_type":r[2],"classification":r[3],"tags":r[4],"quality_score":round(float(r[5]),2),"source":r[6] or ""} for r in rows]}
def compute_quality(status, chunk_count, filename=""):
    s=0.0
    if status=="indexed": s+=40
    elif status=="pending": s+=10
    if chunk_count>0: s+=min(40,chunk_count*4)
    if filename and len(filename)>3: s+=20
    return round(min(100.0,s),2)


# ---- 细化扩展：概览统计 / 分类枚举 / 资产详情 ----
CLASSIFICATIONS = ["public","internal","sensitive","confidential"]
ASSET_TYPES = ["dataset","knowledge_base","chat_log","eval_set","trace"]

def governance_overview(db, tenant_id="default"):
    _ensure(db)
    total=db.execute(text("SELECT COUNT(*) FROM data_assets WHERE tenant_id=:t"),{"t":tenant_id}).scalar() or 0
    avg=db.execute(text("SELECT AVG(quality_score) FROM data_assets WHERE tenant_id=:t"),{"t":tenant_id}).scalar() or 0.0
    by_type=db.execute(text("SELECT asset_type,COUNT(*) c FROM data_assets WHERE tenant_id=:t GROUP BY asset_type"),{"t":tenant_id}).fetchall()
    by_class=db.execute(text("SELECT classification,COUNT(*) c FROM data_assets WHERE tenant_id=:t GROUP BY classification"),{"t":tenant_id}).fetchall()
    return {"total":total,"avg_quality":round(float(avg),2),
            "by_type":[{"asset_type":r[0],"count":r[1]} for r in by_type],
            "by_classification":[{"classification":r[0],"count":r[1]} for r in by_class]}

def get_asset(db, asset_id, tenant_id):
    _ensure(db)
    row=db.execute(text("SELECT id,name,asset_type,classification,tags,quality_score,source,owner,created_at FROM data_assets WHERE id=:id AND tenant_id=:t"),{"id":asset_id,"t":tenant_id}).fetchone()
    if not row: return None
    return {"id":row[0],"name":row[1],"asset_type":row[2],"classification":row[3],"tags":row[4],"quality_score":round(float(row[5]),2),"source":row[6] or "","owner":row[7] or "","created_at":str(row[8])}
