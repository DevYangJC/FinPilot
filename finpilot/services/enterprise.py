"""企业级治理 —— 登录审计/成本分摊/密码策略/备份/数据导出（通用平台能力）。"""
from __future__ import annotations
import csv, io, json, logging, os, shutil
from datetime import datetime
from typing import Any, Optional
from sqlalchemy import text

logger=logging.getLogger(__name__)
_DDL="""CREATE TABLE IF NOT EXISTS login_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id VARCHAR(100) DEFAULT 'default', email VARCHAR(255) NOT NULL,
  success INTEGER DEFAULT 1, ip VARCHAR(64), user_agent VARCHAR(512), reason VARCHAR(255), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_login_logs_tenant ON login_logs(tenant_id,created_at);"""
def _ensure(db):
    for s in _DDL.split(";"):
        if s.strip(): db.execute(text(s))
    db.commit()

def record_login(db, *, email, success, ip="", user_agent="", reason="", tenant_id="default"):
    try:
        _ensure(db)
        db.execute(text("INSERT INTO login_logs (tenant_id,email,success,ip,user_agent,reason) VALUES (:t,:e,:s,:i,:u,:r)"),
                   {"t":tenant_id,"e":email,"s":1 if success else 0,"ip":(ip or "")[:64],"u":(user_agent or "")[:512],"r":(reason or "")[:255]}); db.commit()
    except Exception: logger.warning("login_record_failed",exc_info=True)

def list_login_logs(db, tenant_id="default", page=1, page_size=50, email="", success=None, days=30):
    _ensure(db); w=["tenant_id=:t"]; p={"t":tenant_id}
    if email: w.append("email=:e"); p["e"]=email
    if success is not None: w.append("success=:s"); p["s"]=1 if success else 0
    cond=" AND ".join(w)
    total=db.execute(text(f"SELECT COUNT(*) FROM login_logs WHERE {cond}"),p).scalar() or 0
    rows=db.execute(text(f"SELECT id,email,success,ip,user_agent,reason,created_at FROM login_logs WHERE {cond} ORDER BY created_at DESC LIMIT :l OFFSET :o"),{**p,"l":page_size,"o":(page-1)*page_size}).fetchall()
    return {"total":total,"items":[{"id":r[0],"email":r[1],"success":bool(r[2]),"ip":r[3] or "","user_agent":r[4] or "","reason":r[5] or "","created_at":str(r[6])} for r in rows]}

def cost_allocation(db, tenant_id="default", dim="user", days=30):
    from datetime import timedelta
    from sqlalchemy import func
    from finpilot.database.models import LLMUsageLog
    try: LLMUsageLog.__table__.create(bind=db.get_bind(),checkfirst=True)
    except Exception: pass
    col = {"model":LLMUsageLog.model,"provider":LLMUsageLog.provider}.get(dim,LLMUsageLog.user_id)
    since=datetime.now()-timedelta(days=days)
    rows=db.query(col,func.sum(LLMUsageLog.tokens_in),func.sum(LLMUsageLog.tokens_out),func.sum(LLMUsageLog.cost),func.count(LLMUsageLog.id)).filter(LLMUsageLog.tenant_id==tenant_id,LLMUsageLog.created_at>=since).group_by(col).all()
    key = "model" if dim=="model" else "provider" if dim=="provider" else "user_id"
    return [{key:str(r[0] or "未归属"),"tokens_in":int(r[1] or 0),"tokens_out":int(r[2] or 0),"cost":round(float(r[3] or 0),4),"calls":int(r[4] or 0)} for r in rows]

def password_policy_violations(password, policy):
    v=[]; mn=int(policy.get("min_length",8) or 8)
    if len(password)<mn: v.append(f"密码长度至少 {mn} 位")
    if policy.get("require_upper") and not any(c.isupper() for c in password): v.append("需包含大写字母")
    if policy.get("require_lower") and not any(c.islower() for c in password): v.append("需包含小写字母")
    if policy.get("require_digit") and not any(c.isdigit() for c in password): v.append("需包含数字")
    if policy.get("require_symbol") and not any(c in "!@#$%^&*()_+-=[]{};:,.<>?/~`" for c in password): v.append("需包含特殊符号")
    return v

def backup_dir(): 
    d=os.getenv("FINPILOT_BACKUP_DIR",os.path.expanduser("~/.finpilot/backups")); os.makedirs(d,exist_ok=True); return d

def create_backup(db=None):
    try:
        from finpilot.database.connection import DATABASE_URL
    except Exception: return {"error":"无法获取数据库配置"}
    if not DATABASE_URL or DATABASE_URL.startswith("postgresql"): return {"error":"仅支持 SQLite 备份；PostgreSQL 请用 pg_dump"}
    path=DATABASE_URL.replace("sqlite:///","")
    if ":memory:" in path: return {"error":"内存库不支持备份"}
    if not path.startswith("/"): path=os.path.abspath(path)
    if not os.path.exists(path): return {"error":f"数据库文件不存在: {path}"}
    ts=datetime.now().strftime("%Y%m%d_%H%M%S"); dest=os.path.join(backup_dir(),f"finpilot_{ts}.db")
    shutil.copy2(path,dest); return {"backup_path":dest,"size_bytes":os.path.getsize(dest),"created_at":ts}

def list_backups():
    d=backup_dir()
    return [{"name":f,"path":os.path.join(d,f),"size_bytes":os.path.getsize(os.path.join(d,f))} for f in sorted(os.listdir(d)) if f.endswith(".db")]


# ---- 细化扩展：会话超时配置 / 用户数据导出 / 登录审计导出 ----
def get_session_policy(db, tenant_id="default"):
    try:
        from finpilot.services.settings_reader import get_setting
        idle = int(get_setting(db,"session_idle_timeout_minutes",0,tenant_id) or 0)
    except Exception: idle = 0
    return {"idle_timeout_minutes": idle}

def set_session_policy(db, idle_minutes, tenant_id="default"):
    from finpilot.services.settings_reader import set_setting
    set_setting(db,"session_idle_timeout_minutes",int(idle_minutes),tenant_id)
    return {"idle_timeout_minutes": int(idle_minutes)}

def export_login_logs(db, tenant_id="default", fmt="csv"):
    _ensure(db)
    rows=db.execute(text("SELECT email,success,ip,user_agent,reason,created_at FROM login_logs WHERE tenant_id=:t ORDER BY created_at DESC"),{"t":tenant_id}).fetchall()
    data=[{"email":r[0],"success":bool(r[1]),"ip":r[2] or "","user_agent":r[3] or "","reason":r[4] or "","created_at":str(r[5])} for r in rows]
    if fmt=="json": return json.dumps(data,ensure_ascii=False,indent=2)
    buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=["email","success","ip","user_agent","reason","created_at"]); w.writeheader(); w.writerows(data)
    return buf.getvalue()

def export_user_data(db, user_id, tenant_id="default"):
    profile={"id":user_id}
    try:
        from finpilot.database.models import Conversation, LLMUsageLog
        from sqlalchemy import func
        convs=db.query(Conversation).filter(Conversation.user_id==user_id,Conversation.tenant_id==tenant_id).limit(100).all()
        conv_list=[{"id":getattr(c,"id",""),"title":getattr(c,"title","")} for c in convs]
        usage=db.query(LLMUsageLog).filter(LLMUsageLog.user_id==user_id).order_by(LLMUsageLog.created_at.desc()).limit(200).all()
        usage_list=[{"model":r.model,"tokens_in":r.tokens_in,"tokens_out":r.tokens_out,"cost":r.cost} for r in usage]
    except Exception:
        conv_list, usage_list = [], []
    return {"user": profile, "conversations": conv_list, "llm_usage": usage_list, "exported_at": datetime.now().isoformat()}
