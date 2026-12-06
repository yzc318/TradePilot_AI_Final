"""RC7.7 response-format, diagnostic and real endpoint integration tests (offline)."""
import json
from uuid import uuid4
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from app.advice import provider, zhida_provider
from app.advice.zhida_normalize import normalize_choice
from app.main import create_app
from app.core.config import ROOT
from test_rc76_entitlement import zhida_settings, mock_official

OPTIONS = {"A":"先确认规格、数量、费用承担，再核验交付条件。", "B":"优先核对客户实际生产与交付条件。", "C":{"title":"标准报价", "excerpt":"报价前应核对规格、数量、币种和贸易术语。"}}

@pytest.mark.parametrize('raw,expected', [
 ('当前资料不完整，建议先核对。\nTP_CHOICE=B','B'),
 ('**最终选择：方案 B**，优先确认条件。','B'),
 ('综合考虑后，我建议选择较稳妥的方案。\n我推荐方案 B，因为资料待确认。','B'),
 ('下面是我的选择：\n```json\n{"choice":"A"}\n```\n以上仅供参考。','A'),
 ('推荐方案：B：先核对[1]','B'),
 ('根据演示资料，报价前应核对规格、数量、币种和贸易术语。','C'),
 ('建议采用下列已批准文字：先确认规格、数量、费用承担，再核验交付条件。','A'),
 ('<think>选择：C</think>\n结论：需核验。\nTP_CHOICE=A','A'),
 ('建议先核实。\nTP_CHOICE=A\nTP_CHOICE=B',None),
 ('推荐方案：A 或 B',None),
 ('选择：A\n理由：未核验\n选择：B',None),
 ('{"choice":"A","price":999}',None),
 ('建议选择方案 D，因为资料不足。',None),
 ('未提供足够资料，请核对。',None),
 ('以下为说明：\n```json\n{"choice":"A","status":"BLUE"}\n```',None),
])
def test_natural_answers(raw,expected):
    assert normalize_choice(raw,OPTIONS)[0] == expected


def test_four_workflows_and_original_response_diagnostics(tmp_path,monkeypatch):
    settings=zhida_settings(tmp_path)
    transport,state=mock_official(90,[
        '基于询盘分类，需要先确认生产条件。\nTP_CHOICE=B',
        '选择以下方案：\n```json\n{"choice":"C"}\n```\n建议先核对资料。',
        '推荐方案：B：请先确认营业及收货安排。',
        '从资料来看，建议选择方案 A，因为匹配报价流程。\nTP_CHOICE=A',
        '这是无法对应候选编号的实际返回正文，建议核实。 Bearer fake-rc76-test-secret',
    ])
    real_generate=provider.generate_json
    monkeypatch.setattr(provider,'generate_json',lambda s,m:real_generate(s,m,transport=transport))
    with TestClient(create_app(settings),client=('127.0.0.1',50000)) as c:
        def inquiry():
            return c.post('/api/inquiries',json={'submission_id':str(uuid4()),'customer_id':'cus_001','original_text':'Please quote 500 pcs aluminum brackets.','beijing_datetime':'2026-12-04T22:00','use_ai':True}).json()['data']['analysis']
        inquiry_result=inquiry()
        sample=json.loads((ROOT.parent/'fixtures/day13_quotes.json').read_text())[0]
        quote=c.post('/api/quote/generate',json={k:sample[k] for k in ('product','specification','market','quantity','unit','currency','trade_term')}|{'submission_id':str(uuid4()),'is_demo':True,'use_ai':True}).json()['data']['advice']
        market=c.post('/api/market/insights',json={'country':'JP','use_zhihu':False,'use_ai':True,'contact':{'customer_id':'cus_003','beijing_datetime':'2026-12-04T14:00'}}).json()['data']['guidance']
        demo={'title':'演示报价','category':'报价','source_name':'演示来源','content':'报价应核对规格、成本与交付条件。','tags':['报价'],'is_demo':True}
        assert c.post('/api/knowledge/documents',json=demo).status_code==200
        kb=c.post('/api/knowledge/ask',json={'keyword':'报价','use_ai':True,'limit':5}).json()['data']
        for d in (inquiry_result,quote,market,kb):
            assert d['generation_source']=='AI',d
            assert d['fallback_code'] is None
        assert quote['choice']=='C' and market['choice']=='B'
        assert kb['citations'][0]['snippet'] in kb['answer']
        failed=inquiry()
        assert failed['generation_source']=='TEMPLATE' and failed['fallback_code']=='AI_BAD_OUTPUT'
        assert state['calls'].count('POST')==5
        # Diagnostics return the actual unadopted final answer and identify successful modules.
        diag=c.get('/api/knowledge/zhida-diagnostics').json()['data']
        assert diag['network_calls']==0
        assert len(diag['items'])==5
        assert diag['items'][0]['adopted'] is False
        assert '实际返回正文' in diag['items'][0]['preview']
        assert 'fake-rc76-test-secret' not in json.dumps(diag)
        assert set(x['module'] for x in diag['items'])=={'智能询盘','智能报价','海外商务情报','企业知识库'}
        assert all(x['adopted'] for x in diag['items'][1:])
        assert state['calls'].count('POST')==5  # no retries, no diagnostic quota cost
        assert c.get('/guide/').status_code==200
        assert c.get('/guide/images/figure_26.png').status_code==200
        assert '直答响应诊断' in c.get('/assets/ai-settings/index.html').text
    with TestClient(create_app(settings),client=('192.0.2.1',50000)) as remote:
        assert remote.get('/api/knowledge/zhida-diagnostics').status_code==403


def test_guide_source_anchors_and_assets():
    from html.parser import HTMLParser
    class Guide(HTMLParser):
        def __init__(self):super().__init__();self.ids=[];self.links=[];self.images=[]
        def handle_starttag(self,tag,attrs):
            d=dict(attrs)
            if 'id' in d:self.ids.append(d['id'])
            if tag=='a' and d.get('href','').startswith('#'):self.links.append(d['href'][1:])
            if tag=='img' and d.get('src'):self.images.append(d['src'])
    for guide in [ROOT.parent/'public/guide',ROOT.parent/'dist/guide']:
        g=Guide();g.feed((guide/'index.html').read_text())
        assert len(set(g.images))==26 and all((guide/x).is_file() for x in g.images)
        assert sum(x.startswith('chapter-') for x in g.ids)==13
        assert sum(x.startswith('section-') for x in g.ids)==42
        assert set(g.links)<=set(g.ids) and len(g.ids)==len(set(g.ids))
