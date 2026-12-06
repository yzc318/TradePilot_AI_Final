"""RC7.5 acceptance: actual customer persistence and AI adapter paths without real keys."""
from pathlib import Path
from uuid import uuid4
import json
import httpx
import pytest
from fastapi.testclient import TestClient
from app.core.config import Settings, ROOT
from app.main import create_app
from app.advice import provider
from app.advice import zhida_provider

def settings(tmp_path, **overrides):
    return Settings(**({"_env_file":None,"database_url":f"sqlite:///{(tmp_path/'rc75.db').as_posix()}",
                        "ai_enabled":False,"ai_provider":"zhida","ai_model":"zhida-fast-1p5",
                        "zhihu_access_secret":None,"seed_demo_data":True}|overrides))

def customer_payload(**overrides):
    return {"name":"验收客户","company":"测试公司","country":"美国","country_code":"US",
            "region_code":"US-NY","city":"纽约","customer_timezone":"America/New_York",
            "customer_notes":"旧备注"}|overrides

def test_edit_customer_contact_fields_persist_restart(tmp_path):
    s=settings(tmp_path)
    with TestClient(create_app(s)) as c:
        r=c.post("/api/customer",json=customer_payload(email="test@example.com",phone="+1 555 0100"))
        assert r.status_code==200,r.text
        cid=r.json()["data"]["customer_id"]
        patch={"name":"修改后的客户","company":"新公司","customer_notes":"新备注",
               "email":"new@example.com","phone":"+1 555 0101","last_contact_at":"2026-12-04T15:20:00+08:00"}
        r=c.patch("/api/customer/"+cid,json=patch)
        assert r.status_code==200,r.text
        d=r.json()["data"]
        assert d["last_contact_at"]=="2026-12-04T07:20:00+00:00"
        assert d["customer_notes"]=="新备注" and d["email"]=="new@example.com"
        assert d["is_demo"] is False
    with TestClient(create_app(s)) as c:
        d=c.get("/api/customer/"+cid).json()["data"]
        assert d["name"]=="修改后的客户" and d["company"]=="新公司"
        assert d["last_contact_at"]=="2026-12-04T07:20:00+00:00"
        listed=c.get("/api/customer/list",params={"keyword":"修改后的客户"}).json()["data"]["items"][0]
        assert listed["phone"]=="+1 555 0101" and listed["customer_notes"]=="新备注"
        assert c.patch("/api/customer/"+cid,json={"last_contact_at":"2026-12-04T15:20"}).status_code==422
        assert c.patch("/api/customer/"+cid,json={"last_contact_at":None,"email":None,"phone":None}).status_code==200
        d=c.get("/api/customer/"+cid).json()["data"]
        assert all(d[k] is None for k in ("last_contact_at","email","phone"))
        assert c.get("/ready").json()["data"]["migration"]=="0010"

def test_upgrade_0009_preserves_existing_customer(tmp_path):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine,text
    s=settings(tmp_path)
    engine=create_engine(s.database_url)
    cfg=Config(str(ROOT/"alembic.ini"))
    with engine.begin() as connection:
        cfg.attributes["connection"]=connection
        command.upgrade(cfg,"0009")
        # Insert a real existing row using the prior schema, not the new ORM model.
        connection.execute(text("""INSERT INTO customers
           (id,name,company,country,country_code,region_code,city,timezone,customer_notes,note_scope,is_demo,data_source,created_at,updated_at)
           VALUES ('cus_old_rc74','旧客户','旧公司','美国','US','US-NY','纽约','America/New_York','保留备注','{}',0,'user_input','2026-11-20T00:00:00Z','2026-11-20T00:00:00Z')"""))
    with TestClient(create_app(s)) as c:
        d=c.get("/api/customer/cus_old_rc74").json()["data"]
        assert d["name"]=="旧客户" and d["customer_notes"]=="保留备注" and d["last_contact_at"] is None
        assert c.patch("/api/customer/cus_old_rc74",json={"last_contact_at":"2026-12-04T12:00:00+08:00"}).status_code==200
        assert c.get("/ready").json()["data"]["migration"]=="0010"
    engine.dispose()

def mock_transport():
    calls=[]
    def handler(request):
        calls.append(request.method)
        assert request.url.host=="developer.zhihu.com"
        assert request.headers["Authorization"]=="Bearer fake-rc75-test-secret"
        if request.method=="GET":
            assert request.url.path=="/api/v1/quota"
            return httpx.Response(200,json={"Code":0,"Data":[{"APIID":"zhihu_search","RemainingQuota":9},{"APIID":"zhida_openai","RemainingQuota":2}]})
        assert request.url.path=="/v1/chat/completions"
        request_body=json.loads(request.content)
        assert request_body["model"]=="zhida-fast-1p5" and request_body["stream"] is False
        return httpx.Response(200,json={"choices":[{"finish_reason":"stop","message":{"content":"{\"choice\":\"A\"}"}}]})
    return httpx.MockTransport(handler),calls

@pytest.mark.parametrize("module",["inquiry","quote","market","knowledge"])
def test_each_module_reaches_zhida_adapter(tmp_path,monkeypatch,module):
    s=settings(tmp_path,ai_enabled=True,zhihu_access_secret="fake-rc75-test-secret",zhida_local_24h_limit=1)
    transport,calls=mock_transport()
    original=provider.generate_json
    monkeypatch.setattr(provider,"generate_json",lambda settings,messages:original(settings,messages,transport=transport))
    with TestClient(create_app(s)) as c:
        if module=="inquiry":
            result=c.post("/api/inquiries",json={"submission_id":str(uuid4()),"customer_id":"cus_001","original_text":"Please quote 500 pcs aluminum brackets.","beijing_datetime":"2026-12-04T22:00","use_ai":True})
            assert result.status_code==200,result.text
            d=result.json()["data"]["analysis"]
        elif module=="quote":
            sample=json.loads((ROOT.parent/"fixtures/day13_quotes.json").read_text(encoding="utf-8"))[0]
            req={k:sample[k] for k in ("product","specification","market","quantity","unit","currency","trade_term")}
            result=c.post("/api/quote/generate",json=req|{"submission_id":str(uuid4()),"is_demo":True,"use_ai":True})
            assert result.status_code==200,result.text
            d=result.json()["data"]["advice"]
        elif module=="market":
            result=c.post("/api/market/insights",json={"country":"JP","use_zhihu":False,"use_ai":True,"contact":{"customer_id":"cus_003","beijing_datetime":"2026-12-04T14:00"}})
            assert result.status_code==200,result.text
            d=result.json()["data"]["guidance"]
        else:
            demo={"title":"演示报价","category":"报价","source_name":"演示来源","content":"报价应核对规格、成本与交付条件。","tags":["报价"],"is_demo":True}
            assert c.post("/api/knowledge/documents",json=demo).status_code==200
            result=c.post("/api/knowledge/ask",json={"keyword":"报价","use_ai":True,"limit":5})
            assert result.status_code==200,result.text
            d=result.json()["data"]
        assert d["generation_source"]=="AI",d
        assert d["fallback_code"] is None,d
        assert calls==["GET","POST"]
        if module=="knowledge":
            private=demo|{"title":"正式报价","is_demo":False}
            assert c.post("/api/knowledge/documents",json=private).status_code==200
            d=c.post("/api/knowledge/ask",json={"keyword":"报价","use_ai":True,"limit":5}).json()["data"]
            assert d["generation_source"]=="EXTRACTIVE" and d["fallback_code"]=="PRIVATE_DOCUMENTS_LOCAL_ONLY"
            assert calls==["GET","POST"]

def test_quota_status_missing_key_and_mocked_official_query(tmp_path,monkeypatch):
    with TestClient(create_app(settings(tmp_path))) as c:
        d=c.get("/api/knowledge/ai-status?refresh_quota=true").json()["data"]
        assert not d["ai_enabled"] and not d["ai_key_configured"] and d["fallback_code"]=="AI_MISSING_KEY"
    transport,calls=mock_transport()
    original=zhida_provider.quota_rows
    monkeypatch.setattr(zhida_provider,"quota_rows",lambda secret,timeout:original(secret,timeout,transport))
    with TestClient(create_app(settings(tmp_path,ai_enabled=True,zhihu_access_secret="fake-rc75-test-secret"))) as c:
        d=c.get("/api/knowledge/ai-status?refresh_quota=true").json()["data"]
        assert d["quota_status"]=="AVAILABLE" and d["zhida_remaining"]==2 and d["zhihu_search_remaining"]==9
        assert "fake-rc75-test-secret" not in json.dumps(d)
        assert calls==["GET"]
