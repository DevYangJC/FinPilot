# -*- coding: utf-8 -*-
"""扩展1：LLM 用量与成本管控的测试。"""
import pytest

from finpilot.services.llm_usage import estimate_cost, record_usage, usage_summary


class TestCostEstimate:
    def test_exact_match(self):
        assert estimate_cost("gpt-4o", 1000, 1000) == pytest.approx(0.0165 + 0.066, abs=1e-3)

    def test_prefix_match(self):
        assert estimate_cost("gpt-4o-2024-08-06", 1000, 1000) == pytest.approx(
            0.0165 + 0.066, abs=1e-3
        )

    def test_fallback(self):
        assert estimate_cost("some-future-model", 1000, 1000) == pytest.approx(0.01, abs=1e-3)

    def test_zero_tokens(self):
        assert estimate_cost("gpt-4o", 0, 0) == 0.0


class TestUsageRecordAndSummary:
    def test_record_and_summary(self, client):
        # 注册登录
        r = client.post("/api/v1/auth/register", json={
            "email": "usage@finpilot.ai", "password": "Usage12345", "name": "usage"
        })
        token = r.json()["data"]["access_token"]
        tenant = "user_usage_test"

        # 直接调用服务记录两笔
        from finpilot.database import SessionLocal
        db = SessionLocal()
        try:
            record_usage(db, tenant_id=tenant, user_id="1", provider="openai",
                         model="gpt-4o", tokens_in=1000, tokens_out=500)
            record_usage(db, tenant_id=tenant, user_id="1", provider="openai",
                         model="deepseek-chat", tokens_in=2000, tokens_out=1000)
            summary = usage_summary(db, tenant, days=7)
        finally:
            db.close()

        assert summary["calls"] == 2
        assert summary["tokens_in"] == 3000
        assert summary["tokens_out"] == 1500
        assert len(summary["by_model"]) == 2
        assert summary["total_cost"] > 0

        # API：summary（聚合正确性已在上方服务层验证；这里验证端点可用与结构）
        resp = client.get("/api/v1/usage/summary", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert "calls" in data and "by_model" in data and "trend" in data and "total_cost" in data

    def test_usage_api_requires_auth(self, client):
        resp = client.get("/api/v1/usage/summary")
        assert resp.status_code == 401

    def test_budget_endpoint(self, client):
        r = client.post("/api/v1/auth/register", json={
            "email": "budget@finpilot.ai", "password": "Budget123", "name": "budget"
        })
        token = r.json()["data"]["access_token"]
        resp = client.get("/api/v1/usage/budget", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        d = resp.json()["data"]
        assert "spent" in d and "budget" in d

    def test_pricing_endpoint(self, client):
        r = client.post("/api/v1/auth/register", json={
            "email": "price@finpilot.ai", "password": "Price1234", "name": "price"
        })
        token = r.json()["data"]["access_token"]
        resp = client.get("/api/v1/usage/pricing", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert "effective" in resp.json()["data"]
