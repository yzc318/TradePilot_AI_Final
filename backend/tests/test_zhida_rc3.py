"""Offline regression for official Zhida adapter (no real credentials or network)."""
import json
import sqlite3
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.advice.provider import generate_json, AIError
from app.advice.zhida_provider import _ledger, _connect, quota_rows
from app.advice.prompt import default_output, validate_output
from app.advice import service
from app.main import create_app


def settings(tmp_path, **kwargs):
    opts = dict(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
                ai_enabled=True, ai_provider='zhida', ai_model='zhida-fast-1p5',
                zhihu_access_secret='fake-zhida-test-secret', seed_demo_data=True)
    return Settings(**(opts | kwargs))


class MockZhihu:
    def __init__(self, remaining=2, mode='ok'):
        self.remaining = remaining
        self.mode = mode
        self.requests = []

    @property
    def posts(self):
        return [r for r in self.requests if r.method == 'POST']

    def __call__(self, req):
        self.requests.append(req)
        assert req.url.host == 'developer.zhihu.com'
        assert req.headers['Authorization'] == 'Bearer fake-zhida-test-secret'
        assert abs(int(req.headers['X-Request-Timestamp']) - int(time.time())) <= 10
        if req.method == 'GET':
            assert req.url.path == '/api/v1/quota'
            assert 'zhida_openai' in req.url.params['APIIDs']
            if self.mode == 'bad-quota':
                return httpx.Response(200,json={'Code':0,'Data':[]})
            if self.mode == 'quota-failure':
                return httpx.Response(500,json={})
            return httpx.Response(200,json={'Code':0,'Data':[{'APIID':'zhihu_search','RemainingQuota':9},
                {'APIID':'zhida_openai','RemainingQuota':self.remaining,'TotalQuota':2,'TotalUsed':2-self.remaining if type(self.remaining) is int else None}]})
        assert req.url.path == '/v1/chat/completions'
        body = json.loads(req.content)
        assert set(body) == {'model','messages','stream'} and body['stream'] is False
        assert body['model'] in {'zhida-fast-1p5','zhida-thinking-1p5'}
        if self.mode == 'timeout':
            raise httpx.ReadTimeout('simulated timeout',request=req)
        if self.mode == 'model':
            return httpx.Response(400,json={'error':{'code':'model_not_found'}})
        if self.mode == '429':
            return httpx.Response(429,json={'error':{'code':'rate_limit'}})
        if self.mode == '401':
            return httpx.Response(401,json={})
        if self.mode == 'bad-envelope':
            return httpx.Response(200,json={'choices':[]})
        if self.mode == 'too-large':
            return httpx.Response(200,content=b'x'*70000)
        content = '{"example": true}'
        if len(body['messages']) == 2:
            content = json.dumps(default_output(json.loads(body['messages'][1]['content'])),ensure_ascii=False)
        if self.mode == 'bad-output':
            content = '{"status":"BLUE"}'
        if self.mode == 'fenced':
            content = '```json\n' + content + '\n```'
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':content,'reasoning_content':'not used'}}]})


def run(s,m):
    return generate_json(s,[{'role':'user','content':'json'}],httpx.MockTransport(m))


def fails(s,m,code):
    with pytest.raises(AIError) as exc:
        run(s,m)
    assert exc.value.code == code


@pytest.mark.parametrize('mode', ['ok','fenced'])
def test_exact_contract_and_json_fence(tmp_path,mode):
    s=settings(tmp_path); m=MockZhihu(mode=mode)
    assert json.loads(run(s,m)) == {'example':True}
    assert [r.method for r in m.requests] == ['GET','POST']
    with sqlite3.connect(_ledger(s)) as con:
        assert con.execute('SELECT count(*) FROM attempts WHERE finished_at IS NOT NULL').fetchone()[0] == 1


def test_restart_persistent_rolling_limit(tmp_path):
    m=MockZhihu()
    run(settings(tmp_path,zhida_local_24h_limit=2),m)
    run(settings(tmp_path,zhida_local_24h_limit=2),m)
    fails(settings(tmp_path,zhida_local_24h_limit=2),m,'AI_ZHIDA_LOCAL_LIMIT')
    assert len(m.posts)==2 and len(m.requests)==4


def test_one_attempt_reserve_setting(tmp_path):
    m=MockZhihu(); s=settings(tmp_path,zhida_local_24h_limit=1)
    run(s,m); fails(s,m,'AI_ZHIDA_LOCAL_LIMIT')
    assert len(m.posts)==1


@pytest.mark.parametrize('remaining,mode,code',[(0,'ok','AI_ZHIDA_QUOTA_EXHAUSTED'),(True,'ok','AI_ZHIDA_QUOTA_UNAVAILABLE'),(2,'bad-quota','AI_ZHIDA_QUOTA_UNAVAILABLE'),(2,'quota-failure','AI_ZHIDA_QUOTA_UNAVAILABLE')])
def test_no_post_when_quota_not_verified(tmp_path,remaining,mode,code):
    m=MockZhihu(remaining,mode); s=settings(tmp_path)
    fails(s,m,code)
    assert len(m.posts)==0
    with sqlite3.connect(_ledger(s)) as con:
        assert con.execute('SELECT count(*) FROM attempts').fetchone()[0] == 0


@pytest.mark.parametrize('mode,code',[('timeout','AI_TIMEOUT'),('model','AI_MODEL_NOT_FOUND'),('429','AI_RATE_LIMIT'),('401','AI_AUTH_ERROR'),('bad-envelope','AI_BAD_ENVELOPE'),('too-large','AI_RESPONSE_TOO_LARGE')])
def test_failed_attempt_counted_no_retry(tmp_path,mode,code):
    m=MockZhihu(mode=mode); s=settings(tmp_path,zhida_local_24h_limit=1)
    fails(s,m,code); fails(s,m,'AI_ZHIDA_LOCAL_LIMIT')
    assert len(m.posts)==1


@pytest.mark.parametrize('kwargs,code',[({'ai_enabled':False},'AI_DISABLED'),({'zhihu_access_secret':None},'AI_MISSING_KEY'),({'ai_model':'deepseek-flash'},'AI_MODEL_MISMATCH'),({'ai_model':'zhida-agent'},'AI_MODEL_MISMATCH'),({'zhida_local_24h_limit':0},'AI_ZHIDA_LOCAL_LIMIT')])
def test_disabled_and_mismatches_never_network(tmp_path,kwargs,code):
    m=MockZhihu(); fails(settings(tmp_path,**kwargs),m,code)
    assert not m.requests


def test_pending_reservation_prevents_parallel_post(tmp_path):
    s=settings(tmp_path); m=MockZhihu()
    con=_connect(_ledger(s)); con.execute('INSERT INTO attempts(attempted_at) VALUES (?)',(time.time(),)); con.commit(); con.close()
    fails(s,m,'AI_ZHIDA_BUSY'); assert not m.requests


def test_expired_attempt_exits_rolling_budget(tmp_path):
    s=settings(tmp_path,zhida_local_24h_limit=1); m=MockZhihu()
    con=_connect(_ledger(s)); con.execute('INSERT INTO attempts(attempted_at) VALUES (?)',(time.time()-86401,)); con.commit(); con.close()
    run(s,m); assert len(m.posts)==1


def test_quota_only_never_posts():
    m=MockZhihu()
    rows=quota_rows('fake-zhida-test-secret',transport=httpx.MockTransport(m))
    assert any(x['APIID']=='zhida_openai' for x in rows) and len(m.posts)==0


@pytest.mark.parametrize('mode,expected',[('ok','AI'),('bad-output','TEMPLATE'),('timeout','TEMPLATE')])
def test_real_api_uses_zhida_validates_and_persists_first_result(tmp_path,monkeypatch,mode,expected):
    s=settings(tmp_path); m=MockZhihu(mode=mode)
    monkeypatch.setattr(service,'generate_json',lambda config,messages: generate_json(config,messages,httpx.MockTransport(m)))
    with TestClient(create_app(s)) as c:
        r=c.post('/api/customer/time-check',json={'customer_id':'cus_001','scheduled_at':'2026-11-26T23:00:00+08:00','source_timezone':'Asia/Shanghai','customer_timezone':'America/New_York'})
        assert r.status_code==200
        rule=r.json()['data']; assert rule['status']=='RED'
        body={'customer_id':rule['customer_id'],'check_id':rule['check_id']}
        a=c.post('/api/advice/generate',json=body).json()['data']
        b=c.post('/api/advice/generate',json=body).json()['data']
        assert a==b and len(m.posts)==1
        assert a['status']=='RED' and a['opening_message'] is None and a['generation_source']==expected
        assert a['fact_refs']==rule['reason_codes']
        if mode=='bad-output': assert a['fallback_code']=='AI_BAD_OUTPUT'
        if mode=='timeout': assert a['fallback_code']=='AI_TIMEOUT'
        text=m.posts[0].content.decode('utf-8')
        assert 'Michael Brown' not in text and rule['check_id'] not in text and '2026-11-26' not in text
