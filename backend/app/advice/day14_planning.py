"""Constrained advice planning shared by quote and market. Only approved plans may leave the model.
No raw customer information, business numbers, source text or external titles are sent.
"""
from __future__ import annotations
import json
import re
import queue
import threading
import time
from typing import Literal, Callable, TypeVar
from pydantic import BaseModel, ConfigDict, ValidationError
from app.advice import provider

T=TypeVar("T")
_SLOTS=threading.BoundedSemaphore(4)
QUOTE_PROMPT_VERSION="tradepilot-quote-v2.0"
MARKET_PROMPT_VERSION="tradepilot-market-v2.0"
QUOTE_PROMPT="""你是外贸报价解释与商务谈判助手。输入是服务端已批准的报价依据类别、预算位置、资料状态、联系规则状态和候选行动方案。
选择最适合的完整方案：A 先核对价格依据，B 优先确认可协商条件，C 优先处理资料或联系风险。
仅返回 JSON {"choice":"A"} 或单个 A/B/C。不得输出新价格、成本、日期、状态、供应商、来源、链接或自由文本。数字和证据由后端组装。报价只能是参考区间或示例，不是实际承诺。"""
MARKET_PROMPT="""你是海外商务情报解读助手。输入仅包含国家代码、日历覆盖类别、未核验经验的可用性、联系规则状态和候选行动方案。
选择最适合的完整解读：A 优先日历与沟通准备，B 优先确认企业安排与书面行动，C 优先处理联系或资料风险。
只返回 JSON {"choice":"A"} 或单个 A/B/C。不得虚构节假日、法规、客户习惯、日期、状态、经验内容、链接或额外文字。所有事实由后端引用原数据。"""
class Choice(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    choice:Literal["A","B","C"]

def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError("duplicate key")
        result[k]=v
    return result

def parse_choice(raw, allowed):
    if not isinstance(raw,str) or len(raw)>1024:
        raise provider.AIError("AI_BAD_OUTPUT")
    raw=raw.strip()
    fence=re.fullmatch(r"```(?:json|text)?\s*\n(.*?)\n```",raw,re.S|re.I)
    if fence: raw=fence.group(1).strip()
    try:
        obj={"choice":raw} if raw in allowed else json.loads(raw,object_pairs_hook=_unique)
        selected=Choice.model_validate(obj).choice
        if selected not in allowed: raise ValueError("unknown choice")
        return selected
    except (ValueError,TypeError,ValidationError,RecursionError):
        raise provider.AIError("AI_BAD_OUTPUT") from None

def bounded(fn:Callable[[],T],seconds:float)->T:
    """Cap caller wait; provider retains its own network timeout. Never retry or start
    another call on timeout. Bound the number of outstanding optional calls."""
    if seconds<=0: raise provider.AIError("AI_TIMEOUT")
    if not _SLOTS.acquire(blocking=False): raise provider.AIError("AI_BUSY")
    result=queue.Queue(maxsize=1)
    def worker():
        try: result.put((True,fn()))
        except Exception as exc: result.put((False,exc))
        finally: _SLOTS.release()
    try: threading.Thread(target=worker,daemon=True,name="tradepilot-optional-ai").start()
    except Exception:
        _SLOTS.release()
        raise
    try: ok,value=result.get(timeout=seconds)
    except queue.Empty: raise provider.AIError("AI_TIMEOUT") from None
    if not ok: raise value
    return value

def select_plan(settings,use_ai,prompt,context,options,default,deadline):
    if not use_ai: return default,"TEMPLATE",None
    # Existing provider performs enable/credential/quota checks. Keep mockable provider
    # boundary for transport tests; all accepted model content is still validated.
    remaining=deadline-time.monotonic()
    if remaining<1.0: return default,"TEMPLATE","AI_TIMEOUT"
    try:
        bounded_settings=settings.model_copy(update={"ai_timeout_seconds":max(1.0,min(settings.ai_timeout_seconds,6.0,remaining-0.15))})
        payload={"categories":context,"choices":options}
        messages=[{"role":"system","content":prompt},{"role":"user","content":json.dumps(payload,ensure_ascii=False)}]
        raw=bounded(lambda:provider.generate_json(bounded_settings,messages),remaining)
        return parse_choice(raw,options),"AI",None
    except provider.AIError as exc:
        return default,"TEMPLATE",exc.code
    except Exception:
        return default,"TEMPLATE","AI_UNAVAILABLE"
