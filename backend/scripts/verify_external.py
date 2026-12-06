"""Explicit live credential checks. Without flags only checks local configuration, no network."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.core.config import Settings
from app.advice.prompt import options_for, messages_for, validate_output
from app.advice.provider import generate_json, AIError
from app.advice.zhida_provider import quota_rows
from app.experience.zhihu_client import search_zhihu, ZhihuError


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live-ai', action='store_true',help='实际发起一次当前 AI 提供商调用（可能消耗额度或产生费用）')
    parser.add_argument('--zhihu-quota', action='store_true',help='实际查询知乎账号额度')
    parser.add_argument('--live-zhihu', action='store_true',help='实际查询一次通用经验（可能消耗额度）')
    args=parser.parse_args(); s=Settings(); failed=False
    print(json.dumps({'ai_enabled':s.ai_enabled,'ai_provider':s.ai_provider,'ai_key_configured':bool((s.zhihu_access_secret if s.ai_provider=='zhida' else s.deepseek_api_key) and (s.zhihu_access_secret if s.ai_provider=='zhida' else s.deepseek_api_key).get_secret_value().strip()),'ai_model':s.ai_model,'zhihu_key_configured':bool(s.zhihu_access_secret and s.zhihu_access_secret.get_secret_value().strip()),'live_checks_requested':bool(args.live_ai or args.zhihu_quota or args.live_zhihu)},ensure_ascii=False))
    if not (args.live_ai or args.zhihu_quota or args.live_zhihu):
        print('仅检查配置；尚未验证授权/余额。'); return 0
    if args.live_ai:
        facts={'status':'RED','data_quality':'partial','is_demo':True,'reason_codes':['CUSTOMER_DO_NOT_CONTACT'],'evidence':[]}
        opts=options_for(facts,'zh-CN')
        try:
            out=validate_output(generate_json(s,messages_for(facts,'zh-CN',opts)),opts)
            print('AI LIVE PASS：真实调用已返回合规 JSON（虚构规则样例）',out['decision_summary'])
        except AIError as e: print('AI LIVE FAIL:',e.code); failed=True
        except Exception: print('AI LIVE FAIL: AI_UNAVAILABLE'); failed=True
    secret=s.zhihu_access_secret.get_secret_value().strip() if s.zhihu_access_secret else ''
    if args.zhihu_quota:
        if not secret:
            print('ZHIHU QUOTA FAIL: ZHIHU_NOT_CONFIGURED'); failed=True
        else:
            try:
                rows=quota_rows(secret,min(3.0,s.zhihu_timeout_seconds))
                print('ZHIHU QUOTA:',json.dumps(rows,ensure_ascii=False))
            except AIError as e: print('ZHIHU QUOTA FAIL:',e.code); failed=True
            except Exception: print('ZHIHU QUOTA FAIL: 请核对授权、系统时间、网络与额度（无敏感响应日志）'); failed=True
    if args.live_zhihu:
        try:
            items=search_zhihu('外贸 跨时区 客户沟通 礼仪',3,secret,'https://developer.zhihu.com',s.zhihu_timeout_seconds)
            print('ZHIHU LIVE PASS:',len(items),'条真实检索结果（未核验经验）；零条不等同于接口故障。')
            for item in items: print(item['title'],item['source_url'],item['published_at'])
        except ZhihuError as e: print('ZHIHU LIVE FAIL:',e.code); failed=True
        except Exception: print('ZHIHU LIVE FAIL: ZHIHU_UNAVAILABLE'); failed=True
    return int(failed)

if __name__=='__main__': raise SystemExit(main())
