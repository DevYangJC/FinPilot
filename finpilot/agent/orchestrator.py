"""编排执行层 —— Planner/Supervisor/Subagent/Handoff（通用智能体能力）。

通过 agent_config.agent_type 激活：plan_execute / supervisor / subagent。
subagent 同时提供 dispatch_subagent 工具，供 ReAct 主 agent 派生子任务。
"""
from __future__ import annotations
import json, uuid
from typing import Any, Optional

from .tool_registry import ToolContext, tool_registry


def _substate(question, tenant_id="default", history=None):
    intent="unknown"; params={}
    try:
        from finpilot.llm.intent import classify_intent, extract_parameters
        intent = classify_intent(question, history=history, tenant_id=tenant_id).get("intent","unknown")
        params = extract_parameters(question, intent, history=history, tenant_id=tenant_id)
    except Exception: pass
    return {"question":question,"intent":intent,"parameters":params,"tool_result":{},"answer":"","error":"",
            "conversation_id":"","messages":history or [],"retry_count":0,"react_steps":[],"react_thought":"",
            "react_action":"","react_action_input":"","confidence":0.0,"tenant_id":tenant_id}

def _run_subtask(question, db=None, tenant_id="default", user_id=None, history=None):
    try:
        from finpilot.agent.graph import build_agent
        agent = build_agent(tenant_id=tenant_id, user_id=user_id, db=db)
        final = agent.invoke(_substate(question,tenant_id,history), config={"configurable":{"thread_id":f"sub:{uuid.uuid4().hex}"}})
        return str(final.get("answer","") or "")
    except Exception as e:
        return f"子任务执行失败：{e}"

_WORKERS = [
    {"name":"data_analyst","role":"数据分析师","desc":"财务数据查询统计汇总（nl2sql）","sys":"你是数据分析师，用数据工具得到准确数字后给出结论。"},
    {"name":"researcher","role":"研究员","desc":"联网搜索、文档检索、信息综述（web_search/fetch_url/document_qa）","sys":"你是研究员，收集并综合信息，引用来源。"},
    {"name":"risk_auditor","role":"风控审计师","desc":"风险评估、数据校验（assess_risk/validate_financial_data）","sys":"你是风控审计师，负责风险评估与数据校验。"},
]

def plan_task(question, db=None, tenant_id="default", user_id=None, max_steps=5):
    """LLM 拆解任务；失败降级单步。"""
    try:
        from finpilot.llm.client import LLMClient
        from finpilot.llm.config import get_default_config
        from finpilot.database.connection import SessionLocal
        with SessionLocal() as _db:
            cfg = get_default_config(_db)
        if cfg is None: return [question]
        client = LLMClient(cfg)
        raw = client.chat("你是任务规划器。把用户任务拆解为2-5个自包含子步骤。只输出JSON数组，如[\"步骤1\",\"步骤2\"]。",
                          f"待拆解任务：\n{question}", max_tokens=800)
        steps = json.loads(raw)
        if isinstance(steps,list):
            steps=[str(s).strip() for s in steps if str(s).strip()]
            if 0<len(steps)<=max_steps: return steps
    except Exception: pass
    return [question]

def run_planner(question, db=None, tenant_id="default", user_id=None, history=None, max_steps=5):
    steps = plan_task(question, db, tenant_id, user_id, max_steps)
    results = [f"**步骤 {i}：{s}**\n{_run_subtask(s,db,tenant_id,user_id,history)}" for i,s in enumerate(steps,1)]
    return {"answer":"\n\n".join(results),"intent":"plan_execute","confidence":0.0,
            "steps":[{"step":s,"done":True} for s in steps],"tool_result":{"plan":steps}}

def _route_supervisor(question, db=None, tenant_id="default", user_id=None):
    q=question.lower()
    if any(k in q for k in ("搜索","查找","最新","市场消息","搜索信息")): return "researcher"
    if any(k in q for k in ("风险","校验","合规","审计","预警","舞弊")): return "risk_auditor"
    if any(k in q for k in ("多少","查询","统计","汇总","指标","营业","利润","营收","同比")): return "data_analyst"
    return None

def run_supervisor(question, db=None, tenant_id="default", user_id=None, history=None):
    wname = _route_supervisor(question, db, tenant_id, user_id)
    trace=[{"event":"route","worker":wname}]
    if wname is None:
        answer=_run_subtask(question,db,tenant_id,user_id,history)
    else:
        worker=next(w for w in _WORKERS if w["name"]==wname)
        answer=_run_subtask(question,db,tenant_id,user_id,history)
        trace.append({"event":"worker_done","worker":wname})
    return {"answer":answer,"intent":"supervisor","confidence":0.0,"steps":trace,
            "tool_result":{"route":wname,"workers":[w["name"] for w in _WORKERS]}}

@tool_registry.register(
    name="dispatch_subagent",
    description="派生子智能体独立执行一个子任务，返回子任务最终答案。用于把复杂问题拆成多个子问题分别处理。参数 task 为交给子 agent 的自包含子任务描述。",
    parameters_schema={"task":"str,必填,交给子 agent 的子任务描述"}, tags=["orchestration","subagent"])
def dispatch_subagent(ctx: ToolContext, **kwargs):
    task=(kwargs.get("task") or "").strip()
    if not task: return {"error":"缺少参数: task"}
    return {"task":task,"answer":_run_subtask(task,ctx.db,ctx.tenant_id,ctx.user_id,ctx.history)}
