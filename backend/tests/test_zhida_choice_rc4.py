import json
import httpx
import pytest
from fastapi.testclient import TestClient
from app.advice import service
from app.advice.prompt import options_for, messages_for, validate_output
from app.advice.provider import AIError, generate_json
from app.advice.zhida_choice import prepare, resolve, PROMPT_VERSION
from app.main import create_app
from test_zhida_rc3 import settings, MockZhihu


def context(status='BLUE', quality='partial', demo=True):
    facts={'status':status,'data_quality':quality,'is_demo':demo,'reason_codes':['INSIDE_BUSINESS_HOURS'], 'evidence':[{}]}
    opts=options_for(facts,'zh-CN')
    messages=messages_for(facts,'zh-CN',opts)
    return opts, prepare(messages)


@pytest.mark.parametrize('status', ['BLUE','YELLOW','RED','UNKNOWN'])
@pytest.mark.parametrize('quality,demo',[('partial',True),('verified',False),('partial',False)])
def test_all_choices_preserve_whitelist(status,quality,demo):
    opts,(messages,ctx)=context(status,quality,demo)
    choices=json.loads(messages[1]['content'])['choices']
    for key in choices:
        out=validate_output(resolve(key,ctx),opts)
        assert out['decision_summary']==choices[key]['decision_summary']
        assert out['suggested_opening']==choices[key]['suggested_opening']
        if status in ('RED','UNKNOWN') or (quality!='verified' and not demo):
            assert out['suggested_opening'] is None


@pytest.mark.parametrize('raw', ['A','"A"','{"choice":"A"}','```json\n{"choice":"A"}\n```','```text\nA\n```','  A\n'])
def test_choice_formats(raw):
    opts,(_,ctx)=context()
    validate_output(resolve(raw,ctx),opts)


@pytest.mark.parametrize('raw', ['Z','A or B','选择 A，因为可以立即发邮件','{"choice":"A","status":"BLUE"}', '{"choice":"A","choice":"B"}', '{"choice":[]}', '【A】', 'null', '{"status":"BLUE"}'])
def test_reject_invalid(raw):
    _,(_,ctx)=context('RED')
    with pytest.raises(AIError) as exc:
        resolve(raw,ctx)
    assert exc.value.code=='AI_BAD_OUTPUT'


@pytest.mark.parametrize('day,expected_status,choice,expected_source', [(25,'BLUE','B','AI'),(26,'RED','A','AI'),(26,'RED','A and contact now','TEMPLATE')])
def test_http_choice_persist_and_no_retry(tmp_path,monkeypatch,day,expected_status,choice,expected_source):
    class ChoiceMock(MockZhihu):
        def __call__(self,req):
            if req.method=='GET': return super().__call__(req)
            self.requests.append(req)
            payload=json.loads(req.content)
            assert set(payload)=={'model','messages','stream'}
            assert 'choices' in json.loads(payload['messages'][1]['content'])
            assert 'Michael Brown' not in req.content.decode()
            return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':choice}}]})
    s=settings(tmp_path); m=ChoiceMock()
    monkeypatch.setattr(service,'generate_json',lambda config,messages: generate_json(config,messages,httpx.MockTransport(m)))
    with TestClient(create_app(s)) as c:
        rule=c.post('/api/customer/time-check',json={'customer_id':'cus_001','scheduled_at':f'2026-11-{day}T23:00:00+08:00','source_timezone':'Asia/Shanghai','customer_timezone':'America/New_York'}).json()['data']
        assert rule['status']==expected_status
        body={'customer_id':rule['customer_id'],'check_id':rule['check_id']}
        a=c.post('/api/advice/generate',json=body).json()['data']
        b=c.post('/api/advice/generate',json=body).json()['data']
        assert a==b and len(m.posts)==1 and a['status']==rule['status']
        assert a['generation_source']==expected_source and a['prompt_version']==PROMPT_VERSION
        if expected_status=='RED': assert a['opening_message'] is None
        if expected_source=='TEMPLATE': assert a['fallback_code']=='AI_BAD_OUTPUT'
        else: assert a['fallback_code'] is None
