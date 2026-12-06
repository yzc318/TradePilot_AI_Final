"""Minimal DeepSeek-compatible JSON-mode HTTP adapter, keys remain on server."""
import os
import json
import urllib.request
import urllib.error
from .prompt import messages_for

MODEL_ENDPOINT = "https://api.deepseek.com/chat/completions"

class ModelError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)

def model_enabled() -> bool:
    return os.environ.get("AI_ENABLED", "false").strip().lower() == "true"

def call_model(rule, messages=None):
    if not model_enabled():
        raise ModelError("AI_DISABLED")
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise ModelError("AI_MISSING_KEY")
    model = os.environ.get("AI_MODEL", "deepseek-flash").strip()
    if not model:
        raise ModelError("AI_INVALID_CONFIG")
    data = {
        "model": model,
        "messages": messages if messages is not None else messages_for(rule),
        "response_format": {"type": "json_object"},
        "stream": False,
        "max_tokens": 320,
    }
    request = urllib.request.Request(
        MODEL_ENDPOINT,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + api_key,
                 "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=9) as resp:
            raw = resp.read(65537)
            if len(raw) > 65536:
                raise ModelError("AI_RESPONSE_TOO_LARGE")
    except urllib.error.HTTPError as err:
        if err.code in (401, 403):
            raise ModelError("AI_AUTH_ERROR") from err
        if err.code == 429:
            raise ModelError("AI_RATE_LIMIT") from err
        raise ModelError("AI_HTTP_ERROR") from err
    except (TimeoutError, urllib.error.URLError, OSError) as err:
        raise ModelError("AI_NETWORK_ERROR") from err
    try:
        envelope = json.loads(raw)
        choice = envelope["choices"][0]
        if choice.get("finish_reason") not in ("stop", None):
            raise ValueError("response truncated")
        return choice["message"]["content"]
    except (TypeError, ValueError, KeyError, IndexError) as err:
        raise ModelError("AI_BAD_ENVELOPE") from err
