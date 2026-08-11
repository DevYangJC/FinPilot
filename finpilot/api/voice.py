"""语音链路 API。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from finpilot.api.deps import get_current_user
from finpilot.services import voice

router=APIRouter(prefix="/voice",tags=["Voice"])

@router.post("/transcribe")
def transcribe(file:UploadFile=File(...),_ :dict=Depends(get_current_user)):
    r=voice.transcribe(file.file.read(),file.filename or "audio.webm")
    if "error" in r: raise HTTPException(503,r["error"])
    return {"code":0,"message":"ok","data":r}

@router.post("/synthesize")
def synthesize(body:dict,_ :dict=Depends(get_current_user)):
    text=(body.get("text") or "").strip()
    if not text: raise HTTPException(422,"text 不能为空")
    r=voice.synthesize(text)
    if "error" in r: raise HTTPException(503,r["error"])
    import base64
    from fastapi.responses import Response
    return Response(content=base64.b64decode(r["audio"]),media_type=r.get("content_type","audio/mpeg"))
