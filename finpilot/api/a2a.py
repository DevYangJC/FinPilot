"""A2A 协议 API —— Agent Card + JSON-RPC。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, Request
from finpilot.a2a import JsonRpcRequest
from finpilot.services.a2a_server import a2a_server
from finpilot.middleware.tenant import current_tenant_id

router=APIRouter(tags=["A2A"])

@router.get("/.well-known/agent-card")
def agent_card():
    return {"name":"FinPilot","description":"企业财务智能体平台","url":"/a2a","version":"1.0",
            "skills":[{"id":"react","name":"ReAct"},{"id":"plan_execute","name":"Plan-Execute"},{"id":"supervisor","name":"Supervisor"},{"id":"debate","name":"Debate"}],
            "capabilities":{"streaming":False}}

@router.post("/a2a")
def a2a_rpc(body:dict,request:Request):
    tenant=current_tenant_id.get() or "default"
    return a2a_server.handle(JsonRpcRequest.from_dict(body),tenant_id=tenant).to_dict()
