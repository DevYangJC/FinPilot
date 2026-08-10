# -*- coding: utf-8 -*-
"""扩展3：报告导出（pptx + 导出历史）测试。"""


def _make_report(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "re@finpilot.ai", "password": "Report123", "name": "re"
    })
    token = r.json()["data"]["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    cr = client.post("/api/v1/reports", headers=h, json={
        "title": "导出测试", "summary": "摘要",
        "sections": [{"name": "营收", "value": "100亿"}, {"name": "利润", "value": "10亿"}],
    })
    rid = cr.json()["data"]["id"]
    return token, h, rid


class TestReportExport:
    def test_export_pptx(self, client):
        token, h, rid = _make_report(client)
        r = client.post(f"/api/v1/reports/{rid}/export", headers=h, params={"format": "pptx"})
        assert r.status_code == 200
        url = r.json()["data"]["content_url"]
        assert url.startswith("data:application/vnd.openxmlformats-officedocument.presentationml")

    def test_export_all_formats(self, client):
        token, h, rid = _make_report(client)
        for fmt in ("markdown", "json", "xlsx", "pdf", "pptx"):
            r = client.post(f"/api/v1/reports/{rid}/export", headers=h, params={"format": fmt})
            assert r.status_code == 200, f"{fmt} 导出失败: {r.text[:200]}"

    def test_export_history(self, client):
        token, h, rid = _make_report(client)
        client.post(f"/api/v1/reports/{rid}/export", headers=h, params={"format": "pptx"})
        client.post(f"/api/v1/reports/{rid}/export", headers=h, params={"format": "xlsx"})
        r = client.get("/api/v1/reports/export-history", headers=h)
        assert r.status_code == 200
        d = r.json()["data"]
        assert d["total"] == 2
        fmts = {item["format"] for item in d["items"]}
        assert fmts == {"pptx", "xlsx"}

    def test_export_history_isolated_by_tenant(self, client):
        # 第二个用户看不到第一个用户的导出历史
        token, h, rid = _make_report(client)
        client.post(f"/api/v1/reports/{rid}/export", headers=h, params={"format": "pdf"})
        r2 = client.post("/api/v1/auth/register", json={
            "email": "re2@finpilot.ai", "password": "Report123", "name": "re2"
        })
        h2 = {"Authorization": f"Bearer {r2.json()['data']['access_token']}"}
        r = client.get("/api/v1/reports/export-history", headers=h2)
        assert r.json()["data"]["total"] == 0
