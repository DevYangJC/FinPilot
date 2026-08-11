"""语音链路 —— ASR 语音转文本 + TTS 文本转语音（通用多模态能力）。"""
from __future__ import annotations
import base64, logging, os
from typing import Any
import requests

logger=logging.getLogger(__name__)
_HTTP_TIMEOUT=60

def _cfg(kind):
    p="ASR" if kind=="asr" else "TTS"
    return {"base_url":os.getenv(f"VOICE_{p}_BASE_URL") or os.getenv("OPENAI_BASE_URL","https://api.openai.com/v1"),
            "api_key":os.getenv(f"VOICE_{p}_API_KEY") or os.getenv("OPENAI_API_KEY",""),
            "model":os.getenv(f"VOICE_{p}_MODEL","whisper-1" if kind=="asr" else "tts-1"),
            "voice":os.getenv("VOICE_TTS_VOICE","alloy")}

def transcribe(audio_bytes:bytes, filename="audio.webm"):
    cfg=_cfg("asr")
    if not cfg["api_key"]: return {"error":"未配置语音识别 API Key"}
    try:
        r=requests.post(cfg["base_url"].rstrip("/")+"/audio/transcriptions",headers={"Authorization":f"Bearer {cfg['api_key']}"},
            files={"file":(filename,audio_bytes,"application/octet-stream")},data={"model":cfg["model"]},timeout=_HTTP_TIMEOUT)
        r.raise_for_status(); return {"text":r.json().get("text",""),"model":cfg["model"]}
    except Exception as e: return {"error":f"语音识别失败: {e}"}

def synthesize(text:str):
    cfg=_cfg("tts")
    if not cfg["api_key"]: return {"error":"未配置语音合成 API Key"}
    try:
        r=requests.post(cfg["base_url"].rstrip("/")+"/audio/speech",headers={"Authorization":f"Bearer {cfg['api_key']}"},
            json={"model":cfg["model"],"input":text[:4096],"voice":cfg["voice"],"response_format":"mp3"},timeout=_HTTP_TIMEOUT)
        r.raise_for_status(); return {"audio":base64.b64encode(r.content).decode(),"content_type":"audio/mpeg"}
    except Exception as e: return {"error":f"语音合成失败: {e}"}
