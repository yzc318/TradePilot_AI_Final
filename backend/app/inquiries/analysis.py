"""Extract explicit email facts and assemble a reviewable reply."""
import json
import time
from app.advice.day14_planning import select_plan
import re

from app.advice import provider
from app.knowledge.prompt import choose
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.schemas import KnowledgeSearchRequest
from app.knowledge.service import search_documents

PROMPT_VERSION = "tradepilot-inquiry-v2.1"
LABELS = {
    "product": r"产品(?:名称|型号)?|品名|product(?: name| model)?|item",
    "quantity": r"采购数量|数量|quantity|qty",
    "delivery": r"期望交期|交期|交货时间|发货时间|(?:requested|expected) delivery|delivery(?: date)?|lead time",
    "price": r"目标单价|目标价格?|预算|单价|target (?:unit )?price|budget|unit price",
    "specification": r"规格(?:要求)?|尺寸|specs?|specifications?|dimensions?",
    "sample": r"样品(?:要求|数量)?|sample(?: requirements?| quantity)?",
}
AMOUNT = r"(?<![A-Za-z0-9.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*(?:pieces?|pcs?\.?|units?|sets?|cartons?|kg|个|件|套|台|箱|公斤)(?![A-Za-z0-9])"
PATTERNS = {
    "product": rf"{AMOUNT}\s+of\s+([^,.\n?;，。；]+)",
    "quantity": rf"({AMOUNT})",
    "delivery": r"(?:(?:ship|deliver|arrive)(?:ment|y)?\s+(?:by|before|within|on)\s+|(?:希望|要求|请在)(?:于|在)?\s*)([0-9]{4}-[0-9]{1,2}-[0-9]{1,2}|[0-9]{1,2}月[0-9]{1,2}[日号]|[A-Za-z]{3,9}\s+[0-9]{1,2}(?:,\s*\d{4})?|\d+\s*(?:business days?|days?|weeks?|个月|周|天))",
    "price": r"((?:USD|EUR|JPY|CNY|US\$|\$|€)\s*\d+(?:\.\d+)?(?:\s*(?:/|per)\s*(?:units?|pieces?|pcs?))?)",
    "specification": r"(\b\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?(?:\s*[x×]\s*\d+(?:\.\d+)?)?\s*(?:mm|cm|毫米|厘米)(?=\b|\W|$))",
}
TOPICS = {
    "quote": r"询价|报价|单价|预算|\b(?:quote|quotation|pricing|price|FOB|CIF)\b",
    "delivery": r"交期|发货|到货|交货|\b(?:lead time|ship(?:ment|ping)?|deliver(?:y)?)\b",
    "sample": r"样品|打样|\bsamples?\b",
    "specification": r"规格|尺寸|材质|\b(?:specifications?|dimensions?|material|tolerance)\b",
}
FIELDS_FOR_TOPIC = {
    "quote": ("quantity", "specification"),
    "delivery": ("quantity", "delivery"),
    "sample": ("sample",),
    "specification": ("specification",),
    "general": ("quantity", "specification"),
}
KEYWORDS = {"quote": "报价", "delivery": "交期", "sample": "样品", "specification": "规格"}
FIELD_NAMES = {
    "product": ("产品名称或型号", "product name or model"),
    "quantity": ("采购数量", "order quantity"),
    "delivery": ("期望交货日期", "requested delivery date"),
    "specification": ("具体规格", "required specifications"),
    "sample": ("样品数量和要求", "sample quantity and requirements"),
}
FOLLOW_UP = {
    "quote": ("我们会核对报价条件，再提供正式报价。", "We will review the quotation requirements before confirming a price."),
    "delivery": ("我们会先核对排产，再确认可行的交期。", "We will check production availability before confirming a delivery schedule."),
    "sample": ("我们会核对样品是否可提供，以及相关费用和寄送安排。", "We will check sample availability, costs and dispatch arrangements."),
    "specification": ("我们会核对规格要求，并回复可提供的选项。", "We will review your specifications and confirm which options are available."),
    "general": ("我们会核对需求，再回复具体安排。", "We will review your requirements and follow up with the details."),
}
OPENINGS = {
    "A": ("您好，感谢您的询盘。", "Hello, thank you for your inquiry."),
    "B": ("您好，已收到您的需求。", "Hello, we have received your request."),
}


def _read_field(text: str, unlabelled: str, field: str) -> str | None:
    # Prefer explicit labels. Competing values are left for the user to confirm.
    matches = re.findall(rf"^[ \t]*(?:{LABELS[field]})[ \t]*[:：][ \t]*([^\r\n;；]+)", text, re.I | re.M)
    if not matches and field in PATTERNS:
        if field == "quantity":
            unlabelled = "\n".join(line for line in unlabelled.splitlines() if not re.search(TOPICS["sample"], line, re.I))
        matches = re.findall(PATTERNS[field], unlabelled, re.I)
    values = list(dict.fromkeys(value.strip().strip("，。?.") for value in matches if value.strip()))
    return values[0] if len(values) == 1 and 0 < len(values[0]) <= 180 else None


def _reply_choice(settings, use_ai: bool, topics, pending, choices):
    return select_plan(settings,use_ai,
        '根据询盘类型和待确认字段，从批准的商务回复方案中选择 A 或 B。只返回 {"choice":"A"} 或单个编号；禁止补造价格、交期、库存、供应商、日期和规则状态。',
        {"topics":topics,"pending_fields":pending},choices,"A",time.monotonic()+11.0)


def _knowledge_refs(session, topics):
    repository = KnowledgeRepository(session)
    matches = {}
    for topic in topics:
        if topic in KEYWORDS:
            result = search_documents(repository, KnowledgeSearchRequest(keyword=KEYWORDS[topic], limit=3))
            for item in result["items"]:
                if item["match_in_content"]:
                    matches.setdefault(item["document_id"], item)
    return list(matches.values())[:3]


def analyze(text, session, settings, use_ai: bool):
    # Quoted blocks from earlier messages do not establish the current request.
    latest = re.split(r"(?im)^\s*-{2,}\s*(?:original message|原始邮件)\s*-{2,}", text, maxsplit=1)[0]
    latest = "\n".join(line for line in latest.splitlines() if not line.lstrip().startswith(">"))
    label_pattern = "|".join(LABELS.values())
    unlabelled = re.sub(rf"(?im)^[ \t]*(?:{label_pattern})[ \t]*[:：][^\r\n]*", "", latest)
    fields = {field: _read_field(latest, unlabelled, field) for field in LABELS}
    topics = [topic for topic, pattern in TOPICS.items() if re.search(pattern, latest, re.I)] or ["general"]
    expected = dict.fromkeys(("product", *(field for topic in topics for field in FIELDS_FOR_TOPIC[topic])))
    pending = [field for field in expected if not fields[field]]
    english = not re.search(r"[\u3400-\u9fff]", latest)
    language = "en-US" if english else "zh-CN"
    follow_up = [FOLLOW_UP[topic][english] for topic in topics]
    questions = []
    if pending:
        fields_to_confirm = (", " if english else "、").join(FIELD_NAMES[field][english] for field in pending)
        questions.append(f"Could you confirm the following details: {fields_to_confirm}?" if english else f"麻烦您确认以下信息：{fields_to_confirm}。")
    choices = {
        "A": " ".join([OPENINGS["A"][english], *follow_up, *questions]),
        "B": " ".join([OPENINGS["B"][english], *questions, *follow_up]),
    }
    choice, source, fallback = _reply_choice(settings, use_ai, topics, pending, choices)
    try:
        refs=_knowledge_refs(session,topics)
        knowledge_status="MATCHED" if refs else "NO_MATCH"
    except Exception:
        refs=[];knowledge_status="UNAVAILABLE"
    cautions=["原文提取仅供人工复核；不可编造实际价格、库存、交期或规格。","联系时机以独立规则结果为准，不自动发送。"]
    if "sample" in topics: cautions.append("确认样品费用、数量、检测要求与寄送安排。")
    if "delivery" in topics: cautions.append("区分客户期望日期与实际承诺交期。")
    if knowledge_status=="UNAVAILABLE": cautions.append("知识库暂不可用，已保留本地回复方案。")
    return {
        "fields": fields, "topics": topics, "pending": pending, "reply": choices[choice],
        "reply_language": language, "generation_source": source, "fallback_code": fallback,
        "prompt_version": PROMPT_VERSION, "knowledge_refs": refs, "knowledge_status":knowledge_status,
        "summary":"客户需求："+ "、".join({"quote":"询价","delivery":"交期","sample":"样品","specification":"规格","general":"一般询盘"}[topic] for topic in topics)+"。以原文提取结果及待确认项为准。", "cautions":cautions,
    }
