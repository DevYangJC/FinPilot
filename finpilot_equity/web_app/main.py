"""FinPilot AI 官方 ASGI 入口（README 指定的 uvicorn target）。

所有业务路由 / 中间件 / 健康检查 / WebSocket 的装配统一由
``finpilot.api.app_factory.build_app()`` 负责（单一事实来源），
本文件仅负责数据库初始化与示例数据播种。
"""
import logging

from fastapi import FastAPI

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============== 唯一应用装配入口 ==============
from finpilot.api.app_factory import build_app  # noqa: E402
from finpilot.database import init_db as init_finpilot_db  # noqa: E402
from finpilot.database.connection import SessionLocal as FinPilotSessionLocal  # noqa: E402
from finpilot.database.seed import seed_financial_data  # noqa: E402

# 初始化数据库 + 示例财务数据
init_finpilot_db()
with FinPilotSessionLocal() as _fp_session:
    seed_financial_data(_fp_session)

# 装配并暴露 ASGI app
app: FastAPI = build_app()
