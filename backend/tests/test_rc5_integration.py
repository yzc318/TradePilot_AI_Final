"""RC5 integration: two migration branches, same-origin app, KB citations and cloud access."""
import json
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
import pytest
from app.core.config import ROOT, Settings
from app.core.database import Database
from app.main import create_app
from app.advice import provider

SAMPLE = {"title":"演示报价","category":"报价","content":"报价前核对规格与数量。","source_name":"虚构样例","tags":["报价"],"is_demo":True}

def cfg(tmp_path, **kwargs):
    return Settings(_env_file=None,database_url=f"sqlite:///{(tmp_path/'rc5.db').as_posix()}",**kwargs)

@pytest.mark.parametrize('old_head',['0004','0005','0005_deal_reviews'])
def test_migrate_both_branches(tmp_path,old_head):
    s=cfg(tmp_path,seed_demo_data=False); db=Database(s.database_url); ac=Config(str(ROOT/'alembic.ini'))
    try:
        with db.engine.begin() as conn:
            ac.attributes['connection']=conn
            command.upgrade(ac,old_head)
        with TestClient(create_app(s)) as c:
            assert c.get('/ready').json()['data']['migration']=='0010'
            assert c.get('/api/knowledge/documents').status_code==200
            assert c.get('/api/deal-reviews').status_code==200
        with db.engine.connect() as conn:
            assert {'knowledge_documents','deal_reviews'} <= set(inspect(conn).get_table_names())
    finally: db.dispose()

@pytest.mark.parametrize('path',['/','/customers','/workspace','/deal-reviews','/inquiries','/knowledge/'])
def test_pages_same_origin(tmp_path,path):
    with TestClient(create_app(cfg(tmp_path))) as c:
        r=c.get(path); assert r.status_code==200 and 'text/html' in r.headers['content-type']
        assert 'TradePilot' in r.text
        if path == '/knowledge/':
            assert '<a href="/inquiries">AI 智能询盘</a>' in r.text

def test_kb_answer_and_nonnull_validation(tmp_path):
    with TestClient(create_app(cfg(tmp_path))) as c:
        item=c.post('/api/knowledge/documents',json=SAMPLE).json()['data']
        id=item['document_id']; r=c.post('/api/knowledge/ask',json={'keyword':'报价'}).json()['data']
        assert r['generation_source']=='EXTRACTIVE' and r['citations'][0]['document_id']==id
        assert r['citations'][0]['snippet'] in r['answer'] and r['used_for_decision'] is False
        assert c.patch('/api/knowledge/documents/'+id,json={'title':None}).status_code==422
        assert c.post('/api/knowledge/ask',json={'keyword':'xyz'}).json()['data']['generation_source']=='NONE'

def test_opt_in_kb_ai_uses_only_approved_excerpt(tmp_path, monkeypatch):
    def model(settings,messages):
        assert '报价前核对规格与数量' in messages[1]['content']
        return 'A'
    monkeypatch.setattr(provider,'generate_json',model)
    with TestClient(create_app(cfg(tmp_path,ai_enabled=True))) as c:
        c.post('/api/knowledge/documents',json=SAMPLE)
        r=c.post('/api/knowledge/ask',json={'keyword':'报价','use_ai':True}).json()['data']
        assert r['generation_source']=='AI' and r['answer']=='[1] 报价前核对规格与数量。'
        c.post('/api/knowledge/documents',json=SAMPLE|{'title':'真实报价','is_demo':False})
        r=c.post('/api/knowledge/ask',json={'keyword':'报价','use_ai':True}).json()['data']
        assert r['generation_source']=='EXTRACTIVE' and r['fallback_code']=='PRIVATE_DOCUMENTS_LOCAL_ONLY'

def test_invalid_model_answer_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(provider,'generate_json',lambda *_:'随意修改时间为2027-01-01')
    with TestClient(create_app(cfg(tmp_path,ai_enabled=True))) as c:
        c.post('/api/knowledge/documents',json=SAMPLE)
        r=c.post('/api/knowledge/ask',json={'keyword':'报价','use_ai':True}).json()['data']
        assert r['generation_source']=='EXTRACTIVE' and r['fallback_code']=='AI_BAD_OUTPUT' and '2027' not in r['answer']

def test_cloud_auth_and_no_cross_site_mutation(tmp_path):
    s=cfg(tmp_path,app_env='cloud_demo',cloud_demo_password='test-only-long-password-12345678')
    auth=('team','test-only-long-password-12345678')
    with TestClient(create_app(s)) as c:
        assert c.get('/health').status_code==200
        for route in ['/', '/knowledge/', '/api/customer/list','/api/knowledge/documents','/assets/'+next((ROOT.parent/'dist/assets').glob('index-*.js')).name]:
            assert c.get(route).status_code==401
            assert c.get(route,auth=auth).status_code==200
        assert c.get('/',auth=('team','wrong')).status_code==401
        assert c.get('/docs',auth=auth).status_code==404
        assert c.post('/api/knowledge/documents',json=SAMPLE,auth=auth,headers={'Origin':'https://evil.example'}).status_code==403
        assert c.post('/api/knowledge/documents',json=SAMPLE,auth=auth,headers={'Origin':'http://testserver'}).status_code==200
        assert c.get('/ready',auth=auth).json()['data']['migration']=='0010'

def test_cloud_password_required(tmp_path):
    with pytest.raises(ValueError): cfg(tmp_path,app_env='cloud_demo')
