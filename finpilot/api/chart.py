"""图表生成 API —— 对话/斜杠命令调用。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from finpilot.api.deps import get_current_user
from finpilot.services.charting import generate_chart

router = APIRouter(prefix="/chart", tags=["Chart"])

class ChartBody(BaseModel):
    data: dict[str, Any] = Field(..., description="图表数据")
    chart_type: str = Field("line")
    title: str = ""

@router.post("")
def create_chart(body: ChartBody, _: dict = Depends(get_current_user)) -> dict[str, Any]:
    result = generate_chart(body.data, chart_type=body.chart_type, title=body.title)
    if "error" in result:
        return {"code": -1, "message": result["error"], "data": None}
    return {"code": 0, "message": "ok", "data": result}
