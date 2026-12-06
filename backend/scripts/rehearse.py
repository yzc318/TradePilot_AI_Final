"""Actual HTTP rehearsal against a running LOCAL demo server. No real customer writes."""
import argparse
import json
import httpx

CASES = [
    ("cus_001", "America/New_York", "2026-11-25T23:00:00+08:00", "BLUE"),
    ("cus_001", "America/New_York", "2026-11-26T23:00:00+08:00", "RED"),
    ("cus_002", "Europe/Berlin", "2026-12-24T17:00:00+08:00", "YELLOW"),
    ("cus_001", "America/New_York", "2026-11-22T14:30:00+08:00", "UNKNOWN"),
    ("cus_001", "America/New_York", "2028-11-23T23:00:00+08:00", "UNKNOWN"),
]


def run(client):
    def get(path, **kwargs):
        response = client.get(path, **kwargs)
        response.raise_for_status()
        body = response.json(); assert body['success'], body
        return body['data']
    def post(path, payload):
        response = client.post(path, json=payload)
        response.raise_for_status()
        body = response.json(); assert body['success'], body
        return body['data']
    health = get('/health'); print('健康检查:', health)
    assert get('/ready')['database'] == 'ok'
    customers = {r['customer_id']:r for r in get('/api/customer/list')['items']}
    assert all(cid in customers and customers[cid]['is_demo'] for cid, *_ in CASES), '只可在含标准演示客户的数据库执行；请用全新演示数据库。'
    results=[]
    for n,(cid,zone,instant,want) in enumerate(CASES,1):
        rule=post('/api/customer/time-check',{'customer_id':cid,'scheduled_at':instant,'source_timezone':'Asia/Shanghai','customer_timezone':zone})
        assert rule['is_demo'] and rule['status']==want, '演示客户偏好可能已改动，请用独立新数据库。'
        advice=post('/api/advice/generate',{'check_id':rule['check_id'],'customer_id':cid,'language':'zh-CN'})
        exp=post('/api/experience/search',{'customer_id':cid,'query':'跨时区客户沟通','country_code':customers[cid]['country_code'],'limit':3})
        assert advice['status']==want and advice['check_id']==rule['check_id']
        if want in {'RED','UNKNOWN'}: assert advice['opening_message'] is None
        feedback=post('/api/experience/feedback',{'check_id':rule['check_id'],'customer_id':cid,'feedback_type':'TIMING_ACCURACY','rating':'NEUTRAL','comment':'自动演示回归（虚构客户）'})
        assert feedback['saved']
        history=get('/api/customer/history',params={'customer_id':cid,'page_size':100})
        assert any(x==rule for x in history['items'])
        stored=get('/api/customer/explanations',params={'customer_id':cid,'check_id':rule['check_id']})
        assert any(x['output']==advice for x in stored)
        print(f'场景 {n}: {want} / {advice["generation_source"]} / 经验 {exp["query_status"]} / 反馈已保存 / 快照一致')
        results.append({'scenario':n,'status':want,'generation_source':advice['generation_source'],'experience_query_status':exp['query_status'],'snapshot_unchanged':True,'feedback_saved':True})
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8000',help='本机演示服务地址（仅用于标准演示数据）')
    parser.add_argument('--confirm-demo',action='store_true',help='确认会写入演示历史和反馈；若配置真实第三方 Key 则可能产生费用')
    args=parser.parse_args()
    if not args.confirm_demo: parser.error('请先确认使用独立演示数据库；再加 --confirm-demo。已配置外部服务时可能收费。')
    from urllib.parse import urlparse
    if urlparse(args.url).hostname not in {'localhost','127.0.0.1'}: parser.error('仅允许本机演示服务')
    with httpx.Client(base_url=args.url,timeout=25,trust_env=False) as client:
        print(json.dumps(run(client),ensure_ascii=False,indent=2))
