# -*- coding: utf-8 -*-
"""本次安全加固的回归测试：SSRF 防护、租户注入、scope 管理员门槛。"""
import pytest

from finpilot.text2sql.sandbox import SQLSandbox
from finpilot.text2sql.schema import FINANCIAL_TABLES


class TestSSRFGuard:
    """O1：fetch_url 的 URL/IP 校验。"""

    @pytest.fixture(autouse=True)
    def _import(self):
        from finpilot.agent import web_tools as w
        self._w = w

    @pytest.mark.parametrize(
        "url,expect_safe",
        [
            ("https://example.com/", True),
            ("http://example.com/path", True),
            ("http://localhost:8080/x", False),
            ("http://127.0.0.1/", False),
            ("http://10.0.0.1/", False),
            ("http://192.168.1.1/x", False),
            ("http://169.254.169.254/latest/meta-data/", False),
            ("http://[::1]/", False),
            ("ftp://example.com/", False),
            ("http://example.com:8080/", False),
        ],
    )
    def test_is_safe_http_url(self, url, expect_safe):
        ok, _reason = self._w._is_safe_http_url(url)
        assert ok is expect_safe

    def test_fetch_url_rejects_internal(self):
        r = self._w.fetch_url(None, url="http://169.254.169.254/latest/meta-data/")
        assert "拒绝" in r.get("error", "")


class TestTenantInjection:
    """O2：NL2SQL 租户隔离注入。"""

    def setup_method(self):
        self.sandbox = SQLSandbox(list(FINANCIAL_TABLES.keys()))

    def test_inject_reports_table(self):
        sql = self.sandbox.inject_tenant_filter(
            "SELECT * FROM financial_reports", "user_5"
        )
        assert "financial_reports.tenant_id = 'user_5'" in sql

    def test_inject_accounts_via_subquery(self):
        sql = self.sandbox.inject_tenant_filter(
            "SELECT * FROM financial_accounts", "user_5"
        )
        assert "report_id" in sql and "financial_reports" in sql

    def test_inject_join(self):
        sql = self.sandbox.inject_tenant_filter(
            "SELECT a.balance FROM financial_accounts a "
            "JOIN financial_reports r ON a.report_id = r.id",
            "user_5",
        )
        assert "tenant_id = 'user_5'" in sql

    def test_inject_rejects_write(self):
        with pytest.raises(ValueError):
            self.sandbox.inject_tenant_filter("DELETE FROM financial_reports", "user_5")


class TestScopeAdminGate:
    """O3：普通用户不能自授管理员 scope。"""

    def test_admin_scope_blocked_for_regular_user(self, client):
        # 注册普通用户
        client.post("/api/v1/auth/register", json={
            "email": "scope-user@finpilot.ai", "password": "Scope12345", "name": "scope"
        })
        # 试图用 tools:admin scope 建 key → 应 403
        r = client.post("/api/v1/api-keys", json={"name": "bad", "scopes": ["tools:admin"]})
        assert r.status_code == 403

    def test_regular_scope_allowed(self, client):
        client.post("/api/v1/auth/register", json={
            "email": "scope-user2@finpilot.ai", "password": "Scope12345", "name": "scope2"
        })
        r = client.post("/api/v1/api-keys", json={"name": "ok", "scopes": ["read"]})
        assert r.status_code in (200, 201)
