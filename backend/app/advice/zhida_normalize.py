"""Zhida formatting compatibility for server-owned candidate selections.
Never forward model prose, reasoning, invented facts or unknown fields to the application.
"""
import json
import re
import unicodedata

MAX_CHOICE_TEXT = 16384
_METADATA = {"reason", "reasoning", "explanation", "rationale"}
_FENCE = re.compile(r"```(?:json|text|plaintext)?[ \t]*(?:\r?\n)?(.*?)\s*```", re.S | re.I)
# Labels are anchored: do not search arbitrary prose for a letter.
_LABEL = re.compile(r"(?:(?:我的选择|最终选择|推荐选择|推荐方案|最终答案|选择|答案|选项|方案|候选(?:方案)?|choice|answer|selected(?: choice)?)\s*[:：]?\s*)?(.+)", re.I | re.S)
_RATIONALE = re.compile(r"(?:理由|原因|解释|说明|reason|rationale|explanation)\s*[:：]\s*.+", re.I | re.S)


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate key")
        data[key] = value
    return data


def candidate_context(messages):
    """Recognize the application's existing choices-dictionary contract only."""
    if len(messages) != 2 or messages[0].get("role") != "system" or messages[1].get("role") != "user":
        return None
    try:
        choices = json.loads(messages[1]["content"]).get("choices")
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None
    if not isinstance(choices, dict) or not choices or len(choices) > 26:
        return None
    if not all(re.fullmatch(r"[A-Z]", key) for key in choices):
        return None
    return choices


def _token(text, choices):
    if not isinstance(text, str):
        return None
    value = unicodedata.normalize("NFKC", text).strip().strip("\ufeff").strip()
    # Balanced, cosmetic wrappers only.
    for _ in range(3):
        for left, right in (("**","**"), ("__","__"), ("`","`"), ('"','"'), ("'","'"), ("【","】"), ("(",")")):
            if value.startswith(left) and value.endswith(right) and len(value) > len(left)+len(right):
                value = value[len(left):len(value)-len(right)].strip()
                break
        else:
            break
    value = value.rstrip("。.!！").strip().upper()
    return value if value in choices else None


def normalize_choice(content, choices):
    """Return (canonical selection, format tag), or (None, rejection tag).
    Only an explicit valid ID, or an exact uniquely matching approved option, is accepted.
    """
    if not isinstance(content, str) or not content.strip() or len(content) > MAX_CHOICE_TEXT:
        return None, "invalid_length_or_type"
    raw = content.strip().lstrip("\ufeff").strip()
    # Some providers place a separate reasoning block before the final answer.
    # Remove a single closed prefix, never extract an ID from inside it.
    think = re.fullmatch(r"<think>.*?</think>\s*(.+)", raw, re.S | re.I)
    if think:
        raw = think.group(1).strip()
    fence = _FENCE.fullmatch(raw)
    if fence:
        raw = fence.group(1).strip()
    # A plain ID, lower case, full-width ID, or cosmetically wrapped ID.
    selected = _token(raw, choices)
    if selected:
        return selected, "candidate_id"
    # A full JSON object or JSON string. No duplicate keys or fact-bearing fields.
    try:
        obj = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, TypeError, RecursionError):
        obj = None
    if isinstance(obj, str):
        selected = _token(obj, choices)
        if selected:
            return selected, "json_string"
    if isinstance(obj, dict):
        extra = set(obj) - {"choice"}
        if "choice" in obj and extra <= _METADATA and all(isinstance(obj[k], str) for k in extra):
            selected = _token(obj["choice"], choices)
            if selected:
                return selected, "json_choice_with_ignored_rationale" if extra else "json_choice"
        # A parsed but invalid object must not be interpreted as prose.
        return None, "json_not_candidate"
    # Accept a labelled single answer, optionally followed by a separately labelled rationale.
    # Never accept a list of alternatives or arbitrary prose containing an A/B/C.
    first, sep, rest = raw.partition("\n")
    first = first.strip()
    if first.startswith("**") and first.endswith("**"):
        first = first[2:-2].strip()
    elif first.startswith("__") and first.endswith("__"):
        first = first[2:-2].strip()
    match = _LABEL.fullmatch(first)
    if match and (not sep or not rest.strip() or _RATIONALE.fullmatch(rest.strip())):
        selected = _token(match.group(1), choices)
        if selected:
            # Do not treat a multi-line response with an explicit second selection as a choice.
            if sep and re.search(r"(?im)^\s*(?:最终选择|选择|答案|方案|choice|answer)\s*[:：]", rest):
                return None, "ambiguous_candidate"
            return selected, "labelled_choice"
    # Some model versions echo the approved text instead of its ID.
    matching = [key for key, option in choices.items()
                if isinstance(option, str) and raw == option.strip()]
    if len(matching) == 1:
        return matching[0], "exact_approved_option"
    return None, "unrecognized_candidate"

# RC7.7: interpret a final answer even when Zhida wraps it in natural language.
_basic_choice = normalize_choice
_FINAL_MARKER = re.compile(r'(?im)^\s*(?:[-*#]+\s+)?(?:\*\*|`)?TP_CHOICE\s*[:=：]\s*([A-Z])(?:\*\*|`)?[。.!！]?\s*$')
_EXPLICIT = re.compile(r'(?im)^\s*(?:[-*#]+\s+)?(?:\*\*)?(?:(?:综上(?:所述)?[，,:：]\s*)?(?:我(?:建议|推荐|选择)|建议(?:优先)?选择|推荐选择|最终选择|最终推荐|I (?:recommend|choose))\s*|(?:最终(?:选择|答案|推荐|方案)|推荐(?:选择|方案|选项)|我的选择|建议选择|选择|答案|方案|选项|final (?:answer|choice)|recommended (?:option|choice)|choice|answer)\s*[:：]\s*)(?:\*\*|`|【|\()?\s*(?:方案|选项|option\s+)?\s*([A-Z])(?:\*\*|`|】|\))?\s*(?=$|[。.!！:：、，,\-—（(]|\s)')
_FENCED = re.compile(r'```(?:json|text|plaintext)?[ \t]*\r?\n(.*?)\r?\n```', re.S | re.I)
_CITATION = re.compile(r'(?:\s*(?:\[\d{1,3}\]|\[\[\d{1,3}\]\]|【\d{1,3}†[^】]{1,80}】|\[\^\d{1,3}\]))+\s*$')


def normalize_choice(content, choices):
    selected, shape = _basic_choice(content, choices)
    if selected is not None:
        return selected, shape
    if not isinstance(content, str) or not content.strip() or len(content) > MAX_CHOICE_TEXT:
        return None, shape
    raw = unicodedata.normalize('NFKC', content).strip().lstrip('\ufeff').strip()
    raw = re.sub(r'^<think>.*?</think>\s*', '', raw, count=1, flags=re.S|re.I)
    if raw.startswith(('{','[')):
        return None, shape
    full_fence = _FENCE.fullmatch(raw)
    if full_fence:
        raw = full_fence.group(1).strip()
        if raw.startswith(('{','[')):
            return None, shape
    clean = '\n'.join(_CITATION.sub('', line).strip() for line in raw.splitlines())
    clean = re.sub(r'\*\*([^\n*]+)\*\*', r'\1', clean)
    if re.search(r'(?im)\b[A-Z]\s*(?:或(?:者)?|/|、|\bor\b|\band\b|和)\s*(?:方案|选项)?\s*[A-Z]\b', clean):
        return None, 'ambiguous_candidate'
    found = [m.group(1).upper() for pat in (_FINAL_MARKER, _EXPLICIT) for m in pat.finditer(clean)]
    for m in _FENCED.finditer(raw):
        body = m.group(1).strip()
        choice, _ = _basic_choice(body, choices)
        if choice:
            found.append(choice)
        elif body.startswith(('{','[')):
            return None, 'invalid_embedded_json'
    if found:
        if len(set(found)) != 1 or found[0] not in choices:
            return None, 'ambiguous_or_unknown_choice'
        return found[0], 'explicit_answer_in_prose'
    # A response may echo a complete approved excerpt instead of its ID.
    # Only a unique match is adopted; no new facts or free text enter business outputs.
    norm = lambda x: re.sub(r'\s+', '', unicodedata.normalize('NFKC', x)).strip('。.!！')
    matching = []
    for key, option in choices.items():
        if isinstance(option, str):
            value = option
        elif isinstance(option, dict) and isinstance(option.get('excerpt'), str):
            value = option['excerpt']
        elif isinstance(option, dict):
            value = ''.join(x for x in (option.get('decision_summary'), option.get('suggested_opening')) if isinstance(x,str))
        else:
            continue
        value = norm(value)
        if value and (norm(clean) == value or (len(value) >= 12 and value in norm(clean))):
            matching.append(key)
    # A numbered option whose text is echoed must not contradict its ID.
    if len(matching)==1:
        id_lines = {m.group(1).upper() for m in re.finditer(r'(?im)^\s*(?:[-*#]+\s+)?(?:方案|选项|option\s+)?([A-Z])\s*[:：、—]\s*\S',clean)}
        if not id_lines or id_lines == {matching[0]}:
            return matching[0], 'unique_approved_text_echo'
    return None, 'unrecognized_candidate'
