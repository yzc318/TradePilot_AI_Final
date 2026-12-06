from pathlib import Path
from fastapi.testclient import TestClient
import pytest
from app.core.config import Settings
from app.main import create_app
from app.core.public_demo import take_external_budget, COOKIE
from app.experience import service as experience
from app.experience.schemas import ExperienceSearchRequest
from app.advice import zhida_provider

SAMPLE = {"title":"访客独立资料", "category":"报价", "content":"仅供演示", "source_name":"虚构", "is_demo":True}
def cfg(tmp_path, **kw):
    return Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path/'team.db').as_posix()}",
                    **({"app_env":"cloud_demo","cloud_demo_public":True,"ai_provider":"zhida"} | kw))

def test_public_and_isolation(tmp_path):
    # A real team database is created before starting anonymous review mode.
    with TestClient(create_app(cfg(tmp_path, app_env="local", cloud_demo_public=False))) as team:
        assert team.post("/api/knowledge/documents", json=SAMPLE | {"title":"team-only"}).status_code == 200
    before = (tmp_path/"team.db").read_bytes()
    with TestClient(create_app(cfg(tmp_path)), base_url="https://testserver") as a:
        r = a.get("/")
        assert r.status_code == 200 and "www-authenticate" not in r.headers
        assert "公开评审" in r.text and "请勿录入真实客户或密钥" in r.text
        assert "HttpOnly" in r.headers["set-cookie"] and "Secure" in r.headers["set-cookie"]
        assert a.get("/health").json()["data"]["deployment_scope"] == "CLOUD_PUBLIC_REVIEW"
        assert a.get("/ready").status_code == 200
        assert a.get("/knowledge/").status_code == 200
        assert a.get("/api/customer/list").status_code == 200
        assert a.get("/api/knowledge/documents").json()["data"]["total"] == 0
        assert a.post("/api/knowledge/documents", json=SAMPLE).status_code == 200
        assert a.get("/api/knowledge/documents").json()["data"]["total"] == 1
        # Another browser against the same application, without cookies.
        from starlette.testclient import TestClient as Client
        b = Client(a.app, base_url="https://testserver")
        try:
            assert b.get("/").status_code == 200
            assert a.cookies.get(COOKIE) != b.cookies.get(COOKIE)
            assert b.get("/api/knowledge/documents").json()["data"]["total"] == 0
            assert a.get("/api/knowledge/documents").json()["data"]["total"] == 1
            assert b.post("/api/knowledge/documents", json=SAMPLE, headers={"Origin":"https://evil.example"}).status_code == 403
            assert b.get("/api/knowledge/zhida-diagnostics").status_code == 403
            assert b.get("/docs").status_code == 404
            assert b.post("/api/knowledge/documents", content=b"x"*262145).status_code == 413
        finally:
            b.close()
    assert (tmp_path/"team.db").read_bytes() == before

def test_configuration_and_budget(tmp_path):
    with pytest.raises(ValueError):
        cfg(tmp_path, cloud_demo_public=False)
    with pytest.raises(ValueError):
        cfg(tmp_path, ai_enabled=True, ai_provider="deepseek")
    with pytest.raises(ValueError):
        cfg(tmp_path, seed_demo_data=False)
    s = cfg(tmp_path)
    assert take_external_budget(s, "search", 1)
    assert not take_external_budget(cfg(tmp_path), "search", 1)
    assert take_external_budget(s, "quota_status", 1)

def test_search_quota_fallback(tmp_path, monkeypatch):
    experience.reset_cache()
    settings = cfg(tmp_path, zhihu_access_secret="test-not-a-real-key", public_demo_search_24h_limit=1)
    calls = []
    monkeypatch.setattr(zhida_provider, "quota_rows", lambda *a: [{"APIID":"zhihu_search","RemainingQuota":0}])
    monkeypatch.setattr(experience, "search_zhihu", lambda *a, **k: calls.append(1))
    body = ExperienceSearchRequest(query="外贸沟通", limit=3)
    r = experience.search(body, settings)
    assert r["index"]["is_demo_index"] and not calls
    r = experience.search(body, settings)
    assert r["degradation"]["reason"] == "ZHIHU_RATE_LIMIT" and not calls


def test_session_limit_and_expiry(tmp_path, monkeypatch):
    from app.core import public_demo
    now = [1000.0]
    monkeypatch.setattr(public_demo, "monotonic", lambda: now[0])
    s = cfg(tmp_path, public_demo_max_sessions=1, public_demo_session_seconds=60)
    with TestClient(create_app(s), base_url="https://testserver") as a:
        assert a.get("/").status_code == 200
        assert a.post("/api/knowledge/documents", json=SAMPLE).status_code == 200
        b = TestClient(a.app, base_url="https://testserver")
        try:
            assert b.get("/").status_code == 429
            now[0] += 61
            assert b.get("/").status_code == 200
            assert b.get("/api/knowledge/documents").json()["data"]["total"] == 0
        finally:
            b.close()

def test_public_search_attempt_and_cache(tmp_path, monkeypatch):
    experience.reset_cache()
    settings = cfg(tmp_path, zhihu_access_secret="another-test-key", public_demo_search_24h_limit=1)
    calls = []
    monkeypatch.setattr(zhida_provider, "quota_rows", lambda *a: [{"APIID":"zhihu_search","RemainingQuota":8}])
    def remote(*args, **kwargs):
        calls.append(args[0])
        return [{"entry_id":"mock","title":"演示检索","snippet":"测试","source_url":"https://www.zhihu.com/question/1",
                 "published_at":None,"author":"test"}]
    monkeypatch.setattr(experience, "search_zhihu", remote)
    body = ExperienceSearchRequest(query="外贸沟通", limit=3)
    assert not experience.search(body, settings)["index"]["is_demo_index"]
    assert experience.search(body, settings)["cache"]["hit"]
    assert experience.search(ExperienceSearchRequest(query="另一问题", limit=3), settings)["index"]["is_demo_index"]
    assert len(calls) == 1
    experience.reset_cache()
