"""Interpret country calendar scope and references; never use them as rule authority."""
from app.advice.day14_planning import MARKET_PROMPT,MARKET_PROMPT_VERSION,select_plan
from app.core.responses import utc_now

def guidance(settings,country,market,references,use_ai,timing,deadline):
    state=timing["status"] if timing else None
    items=references["items"]
    real=[item for item in items if item["source_type"]=="ZHIHU_REFERENCE" and item.get("source_url") and not item.get("is_demo")]
    demo=[item for item in items if item["source_type"]=="DEMO_REFERENCE"]
    reference_state="ZHIHU" if real else "DEMO" if demo else "NONE"
    summary=f'{market["name"]}商务日历的覆盖范围：{market["scope"]}。'
    if real:summary+=f" 检索到 {len(real)} 条未核验知乎经验，可打开原始来源核对，不据此推断所有客户的习惯。"
    elif demo:summary+=f" 当前只有 {len(demo)} 条本地演示参考，不是真实知乎检索。"
    else:summary+=" 暂无可用经验，不编造来源。"
    if references["cache"]["hit"]:summary+=" 本次为缓存结果，请留意原检索时间。"
    options={
        "A":market["tip"],
        "B":"先确认对方的营业与收货安排，再发一封列明待确认事项、当地截止时间和备用时间的邮件。",
        "C":"优先核对客户地区、当地时间、假期覆盖及联系偏好；有缺项时先补充资料再确定联系计划。"
    }
    default="C" if state in ("RED","UNKNOWN") else "A"
    choice,source,fallback=select_plan(settings,use_ai,MARKET_PROMPT,
        {"country":country,"reference_state":reference_state,"cached":references["cache"]["hit"],
         "timing_status":state,"has_customer":bool(timing)},options,default,deadline)
    risks=[market["risk"],"社区经验没有经过事实核验；贸易法规、合规、税务和企业营业安排请向官方或客户确认。"]
    actions=[options[choice],"查看日历来源和覆盖年份，向客户确认实际营业安排。"]
    if timing:
        risks.append({"RED":"后端规则 RED：当前不宜联系。","UNKNOWN":"后端规则 UNKNOWN：资料不足，不代表允许联系。",
                      "YELLOW":"后端规则 YELLOW：谨慎联系。","BLUE":"后端规则 BLUE：可考虑联系，不代表对方一定回复。"}[state])
        actions.append("以联系时机规则快照和推荐窗口为准；商务情报不改写规则结果。")
        if timing.get("is_demo"):risks.append("关联客户使用演示规则，不可当作正式触达许可。")
    else:actions.append("正式触达前请到联系时机判断页选择实际客户和时间。")
    if reference_state!="ZHIHU":risks.append("外部经验不可用或未检索，不作为已核实事实。")
    if fallback:risks.append("外部 AI 未采用（"+fallback+"），已使用本地建议。")
    return {"next_step":summary+"\n\n行动建议："+ " ".join(actions)+"\n\n风险："+ " ".join(risks),
            "interpretation":summary,"communication_advice":actions,"risks":risks,
            "evidence_refs":[{"entry_id":item["entry_id"],"source_type":item["source_type"]} for item in items],
            "generation_source":source,"fallback_code":fallback,"generated_at":utc_now(),
            "prompt_version":MARKET_PROMPT_VERSION,"choice":choice}
