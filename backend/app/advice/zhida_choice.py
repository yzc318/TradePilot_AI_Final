"""Constrained realization for Zhida without relying on provider JSON mode.
The model selects one approved phrasing combination; server owns every factual field.
"""
import json
import logging
import re
from itertools import product

from app.advice.prompt import SYSTEM_PROMPT, default_output, validate_output, _no_duplicate_keys
from app.advice.provider import AIError

PROMPT_VERSION = 'tradepilot-ai-prompt-v4.1-zhida-choice'
CHOICE_PROMPT = '''你是 TradePilot AI 的语言表达选择器。输入是后端批准的表达候选及去标识化规则分类。
请选择最适合当前状态的一个候选编号。只回复 choices 中一个编号（例如 A），不要输出解释、标点、Markdown、其他字段或外部信息。
不得修改规则状态、事实、时间、节假日、证据或推荐窗口；不要重新判断。所有最终文字由后端按编号恢复。'''
logger = logging.getLogger(__name__)


def prepare(messages):
    # This adapter applies only to the known TradePilot V4 business prompt.
    if len(messages) != 2 or messages[0] != {'role': 'system', 'content': SYSTEM_PROMPT} or messages[1].get('role') != 'user':
        return messages, None
    data = json.loads(messages[1]['content'])
    choices = {}
    for i, (summary, opening) in enumerate(product(data['summaries'], data['openings'])):
        result = default_output(data)
        result['decision_summary'] = summary
        result['suggested_opening'] = opening
        choices[chr(65+i)] = result
    # Retain only safe categories and approved wording from the original prompt.
    input_data = {**data, 'choices': {key: {'decision_summary': val['decision_summary'],
                                            'suggested_opening': val['suggested_opening']}
                                      for key, val in choices.items()}}
    return [{'role': 'system', 'content': CHOICE_PROMPT},
            {'role': 'user', 'content': json.dumps(input_data, ensure_ascii=False)}], (data, choices)


def resolve(content, context):
    if context is None:
        return content
    opts, choices = context
    raw = content.strip()
    # A single fenced value is harmless. Do not extract tokens from arbitrary prose.
    fence = re.fullmatch(r'```(?:json|text)?\s*\n(.*?)\n```', raw, flags=re.DOTALL|re.IGNORECASE)
    if fence:
        raw = fence.group(1).strip()
    if raw in choices:
        selected = choices[raw]
    else:
        try:
            parsed = json.loads(raw, object_pairs_hook=_no_duplicate_keys)
        except (ValueError, TypeError, RecursionError):
            logger.warning('Zhida choice rejected: invalid choice format')
            raise AIError('AI_BAD_OUTPUT') from None
        if isinstance(parsed, str) and parsed in choices:
            selected = choices[parsed]
        elif isinstance(parsed, dict) and set(parsed) == {'choice'} and isinstance(parsed['choice'], str) and parsed['choice'] in choices:
            selected = choices[parsed['choice']]
        else:
            # Backward compatibility only for an already fully approved five-field object.
            try:
                selected = validate_output(raw, opts)
            except AIError:
                logger.warning('Zhida choice rejected: unknown choice or non-approved fields')
                raise
    # Always run the original strict validator on the reconstructed response.
    encoded = json.dumps(selected, ensure_ascii=False)
    validate_output(encoded, opts)
    return encoded
