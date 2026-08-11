"""Webhook 触发 —— 外部事件通过 HTTP 触发 agent 执行（通用智能体能力）。"""
from __future__ import annotations
import json, logging, secrets, threading, uuid
from typing import Any, Optional
import requests
from sqlalchemy import text

logger = logging.getLogger(__name__)
_DDL = """
CREATE TABLE IF NOT EXISTS webhook_triggers (
  id VARCHAR(100) PRIMARY KEY, tenant_id VARCHAR(100) DEFAULT 'default', name VARCHAR(255) NOT NULL,
  secret VARCHAR(255) NOT NULL, question_template TEXT DEFAULT '{payload}', agent_type VARCHAR(64) DEFAULT 'react',
  callback_url VARCHAR(512) DEFAULT '', is_active INTEGER DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS webhook_executions (
  id VARCHAR(100) PRIMARY KEY, trigger_id VARCHAR(100), status VARCHAR(32) DEFAULT 'submitted',
  question TEXT, answer TEXT, error TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
"""
def _ensure(db):
    for s in _DDL.split(";"):
        if s.strip(): db.execute(text(s))
    db.commit()

def create_trigger(db, *, name, tenant_id="default", question_template="{payload}", agent_type="react", callback_url=""):
    _ensure(db); tid=str(uuid.uuid4()); secret=secrets.token_urlsafe(24)
    db.execute(text("INSERT INTO webhook_triggers (id,tenant_id,name,secret,question_template,agent_type,callback_url,is_active) VALUES (:id,:t,:n,:s,:q,:a,:c,1)"),
               {"id":tid,"t":tenant_id,"n":name,"s":secret,"q":question_template,"a":agent_type,"c":callback_url}); db.commit()
    return {"id":tid,"name":name,"secret":secret,"question_template":question_template,"agent_type":agent_type,"callback_url":callback_url,"tenant_id":tenant_id}

def get_trigger(db, tid):
    _ensure(db)
    row=db.execute(text("SELECT * FROM webhook_triggers WHERE id=:id"),{"id":tid}).fetchone()
    if not row: return None
    return {"id":row[0],"tenant_id":row[1],"name":row[2],"secret":row[3],"question_template":row[4],"agent_type":row[5],"callback_url":row[6] or "","is_active":bool(row[7])}

def list_triggers(db, tenant_id="default"):
    _ensure(db)
    rows=db.execute(text("SELECT * FROM webhook_triggers WHERE tenant_id=:t ORDER BY created_at DESC"),{"t":tenant_id}).fetchall()
    return [{"id":r[0],"name":r[2],"agent_type":r[5],"callback_url":r[6] or "","is_active":bool(r[7])} for r in rows]

def delete_trigger(db, tid):
    _ensure(db)
    r=db.execute(text("DELETE FROM webhook_triggers WHERE id=:id"),{"id":tid}); db.commit(); return r.rowcount>0

def _run(exec_id, trigger, question, tenant_id):
    try:
        from finpilot.agent.graph import run_agent
        from finpilot.database.connection import SessionLocal
        with SessionLocal() as db:
            db.execute(text("UPDATE webhook_executions SET status='working' WHERE id=:id"),{"id":exec_id}); db.commit()
            result=run_agent(question, tenant_id=tenant_id, db=db, agent_config=type("_AC",(),{"agent_type":trigger.get("agent_type","react"),"model_id":None})())
            ans=str(result.get("answer",""))
            db.execute(text("UPDATE webhook_executions SET status='completed',answer=:a WHERE id=:id"),{"a":ans,"id":exec_id}); db.commit()
        if trigger.get("callback_url"):
            requests.post(trigger["callback_url"], json={"execution_id":exec_id,"status":"completed","answer":ans}, timeout=15)
    except Exception as e:
        try:
            from finpilot.database.connection import SessionLocal
            with SessionLocal() as db:
                db.execute(text("UPDATE webhook_executions SET status='failed',error=:e WHERE id=:id"),{"e":str(e),"id":exec_id}); db.commit()
        except Exception: pass

def fire(db, trigger, payload, tenant_id="default"):
    _ensure(db); exec_id=str(uuid.uuid4())
    ps = json.dumps(payload,ensure_ascii=False) if isinstance(payload,(dict,list)) else str(payload)
    question = trigger["question_template"].replace("{payload}",ps) if "{payload}" in trigger["question_template"] else trigger["question_template"]+"\n"+ps
    db.execute(text("INSERT INTO webhook_executions (id,trigger_id,status,question) VALUES (:id,:t,'submitted',:q)"),{"id":exec_id,"t":trigger["id"],"q":question}); db.commit()
    threading.Thread(target=_run,args=(exec_id,trigger,question,tenant_id),daemon=True).start()
    return {"execution_id":exec_id,"status":"submitted"}
