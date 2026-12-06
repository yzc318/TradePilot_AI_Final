"""Build explanations and action plans without changing numerical quote fields."""
from app.advice.day14_planning import QUOTE_PROMPT,QUOTE_PROMPT_VERSION,select_plan

def build_advice(settings,body,basis,price,cost,orders,knowledge,knowledge_status,timing,deadline):
    position=price["target_position"] if price else None
    state=timing["status"] if timing else None
    if basis=="HISTORY":
        explanation=f"参考区间来自 {len(orders)} 条符合产品、市场、规格、币种、贸易术语及数量范围的历史成交；最低和最高单价形成区间，中位数为建议单价。历史成交不等于当前行情。"
    elif basis=="DEMO_COST":
        explanation="参考区间来自虚构成本表（材料、加工、包装）和后端设定加成区间，建议单价为区间中点。未包含所有实际物流、税费和利润因素。"
    else:
        explanation="可比成交不足两条，且没有适用的示例成本。资料不足，系统不生成价格；补录匹配成交或核验成本后重新计算。"
    if body.is_demo:
        explanation+=" 本次为示例数据，仅供演示。"
    if position:
        explanation+=" 客户目标价"+{"BELOW":"低于参考区间。","IN_RANGE":"处于参考区间。","ABOVE":"高于参考区间。"}[position]
    if knowledge_status=="MATCHED":
        explanation+=f" 已匹配 {len(knowledge)} 条企业资料原文，仅供规格、条款和沟通参考，不用于价格计算。"
    elif knowledge_status=="UNAVAILABLE":
        explanation+=" 企业知识库暂不可用，不影响后端计算。"
    else:
        explanation+=" 企业知识库暂无匹配正文。"
    options={
        "A":"先核对规格、数量、成本构成和费用承担，再用可追溯依据说明报价。",
        "B":"先确认包装、交期、分批交付和付款条件；将可协商条件与单价分开，未经核实不承诺降价。",
        "C":"优先补齐缺项、核验参考资料与联系安排；在信息确认后再出具正式报价。"
    }
    if position=="BELOW":options["A"]="目标价低于参考区间。先核对成本与规格，再讨论数量、包装或交付范围；不承诺无依据的折扣。"
    if position=="ABOVE":options["A"]="目标价高于参考区间，不代表一定能成交；按经核验的成本与合同条款给出一致报价。"
    if basis=="INSUFFICIENT":
        options={"A":"先补齐成本或可比成交，再回复具体报价。",
                 "B":"先确认规格、数量、费用承担与交付范围，待成本核验后另发价格。",
                 "C":"资料不足，暂缓给出任何单价；记录待确认事项和后续核实计划。"}
    default="C" if state in {"RED","UNKNOWN"} else "A"
    choice,source,fallback=select_plan(settings,body.use_ai,QUOTE_PROMPT,
        {"basis":basis,"target_position":position,"knowledge_status":knowledge_status,
         "has_delivery":bool(body.delivery_date),"timing_status":state,"is_demo":body.is_demo},
        options,default,deadline)
    risks=["参考区间不是实时报价或价格承诺；对外发送前核验成本、费用承担、有效期、付款和交货条件。"]
    if body.is_demo:risks.append("本次使用虚构样本，适用于演示。")
    if basis=="HISTORY":risks.append("可比样本数量和时间有限；确认市场、规格、币种、数量和贸易术语仍可比较。")
    if basis=="INSUFFICIENT":risks.append("无可靠价格依据，不填造单价或具体供应商。")
    if not body.delivery_date:risks.append("交期未填写，请先确认生产和运输安排。")
    elif timing and timing["china_local_datetime"][:10]>body.delivery_date.isoformat():risks.append("计划联系日期晚于期望交付日期，请先与客户确认时间。")
    if state in ("RED","UNKNOWN","YELLOW"):
        risks.append({"RED":"联系规则 RED：当前不宜联系，先查看规则原因和推荐窗口。",
                      "UNKNOWN":"联系规则 UNKNOWN：信息不足，不代表可以联系，先核验缺项。",
                      "YELLOW":"联系规则 YELLOW：谨慎安排联系，先核对客户偏好。"}[state])
    if timing and timing.get("is_demo"):risks.append("联系规则为演示快照，不构成真实客户触达许可。")
    if knowledge_status=="UNAVAILABLE":risks.append("知识库检索异常，已使用基础解释；请人工补核资料。")
    if fallback:risks.append("外部 AI 未采用（"+fallback+"），已返回本地审核方案。")
    refs=[{"type":"history","id":row["id"]} for row in orders]
    if cost:refs.append({"type":"demo_cost","id":cost["source_id"]})
    refs += [{"type":"knowledge","id":row["citation_id"]} for row in knowledge]
    return {"explanation":explanation,"negotiation":options[choice],"risks":risks,"generation_source":source,
            "fallback_code":fallback,"prompt_version":QUOTE_PROMPT_VERSION,"choice":choice,"evidence_refs":refs}
