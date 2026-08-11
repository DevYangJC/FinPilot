# -*- coding: utf-8 -*-
"""FinPilot 唯一应用装配入口（单一事实来源）。

统一创建并装配 FastAPI 应用，消除历史上的双入口（``finpilot.api.router:app``
与 ``finpilot_equity.web_app.main:app`` 各自建 app、手工同步中间件/路由，
曾导致 /health/* 漏挂、容器健康检查永远失败的回归）。

所有部署入口（Docker、uvicorn 命令行、测试）都通过本函数获取 app：
    app = build_app()
"""
from __future__ import annotations

import logging

from fastapi import FastAPI

from finpilot.api.router import configure_middleware, create_router
from finpilot.core.logging import setup_logging

logger = logging.getLogger(__name__)


def build_app() -> FastAPI:
    """创建并装配完整的 FinPilot 应用。

    职责：
    - 初始化日志
    - 挂载 CORS / 中间件 / lifespan（含订阅调度、MCP 工具加载、RAG 重建等）
    - 挂载 /api/v1 业务路由
    - 挂载 /ws/notifications WebSocket 与 /health/* 健康检查（根路径，无 /api/v1 前缀）
    """
    setup_logging()
    app = FastAPI(title="FinPilot AI", version="2.0.0")
    configure_middleware(app)
    app.include_router(create_router())

    # WebSocket 实时通知端点：与前端 useWebSocket.ts 默认 URL `/ws/notifications` 对齐
    try:
        from finpilot.api.websocket import router as websocket_router
        app.include_router(websocket_router)
    except Exception as exc:  # noqa: BLE001
        logger.warning("websocket_router 加载失败: %s", exc)

    # 生产级健康检查端点：挂载在 app 根路径 /health/*（非 /api/v1），
    # 供 K8s readiness/liveness 探针与 Docker/compose 健康检查探活（无需 cookie 认证）。
    try:
        from finpilot.api.health import router as health_router
        app.include_router(health_router)
    except Exception as exc:  # noqa: BLE001
        logger.warning("health_router 加载失败: %s", exc)

    # A2A 协议端点：挂载在 app 根路径（/.well-known/agent-card + /a2a）
    try:
        from finpilot.api.a2a import router as a2a_router
        app.include_router(a2a_router)
    except Exception as exc:  # noqa: BLE001
        logger.warning("a2a_router 加载失败: %s", exc)

    return app
