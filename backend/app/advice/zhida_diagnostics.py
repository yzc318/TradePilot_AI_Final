"""Local-only ephemeral final-answer diagnostics. Never store prompts or reasoning."""
from collections import deque
from threading import Lock
from datetime import datetime, timezone
import re
from app.advice.zhida_normalize import normalize_choice

_LOCK = Lock()
_RECORDS = deque(maxlen=8)


def _module(messages):
    prompt = messages[0].get('content', '')
    for phrase, name in (('语言表达选择器','联系时间'),('询盘类型','智能询盘'),('报价解释','智能报价'),('商务情报解读','海外商务情报'),('知识库的检索片段','企业知识库')):
        if phrase in prompt:
            return name
    return '直答候选任务'


def record_response(settings, messages, candidates, content, shape, selected, accepted):
    if settings.app_env != 'local':
        return
    preview = re.sub(r'(?is)<think>.*?(?:</think>|$)', '[思考内容已省略]', content)
    for key in (settings.zhihu_access_secret, settings.deepseek_api_key, settings.api_key):
        if key and key.get_secret_value():
            preview = preview.replace(key.get_secret_value(), '[密钥已隐藏]')
    preview = re.sub(r'(?i)Bearer\s+[A-Za-z0-9._-]{8,}', 'Bearer [已隐藏]', preview)
    preview = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[邮箱已隐藏]', preview)
    preview = re.sub(r'\b[A-Fa-f0-9]{32,}\b', '[长令牌已隐藏]', preview)[:8000]
    replay_choice, replay_shape = normalize_choice(preview, candidates)
    row = {'at':datetime.now(timezone.utc).isoformat(), 'module':_module(messages), 'format':shape,
           'selected':selected, 'adopted':accepted, 'length':len(content), 'preview':preview,
           'truncated':len(content)>8000, 'offline_replay':{'choice':replay_choice,'format':replay_shape}, 'model':settings.ai_model}
    with _LOCK:
        _RECORDS.appendleft((settings.database_url,row))


def recent(settings):
    if settings.app_env != 'local':
        return []
    with _LOCK:
        return [row.copy() for database,row in _RECORDS if database == settings.database_url]
