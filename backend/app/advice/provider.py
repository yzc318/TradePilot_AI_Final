"""AI providers: existing DeepSeek and opt-in Zhihu Zhida. No automatic retries."""
import json
import time
import httpx
from app.core.config import Settings

ENDPOINT = "https://api.deepseek.com/chat/completions"
MAX_BODY = 65536


class AIError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def generate_json(settings: Settings, messages: list[dict], transport=None) -> str:
    if not settings.ai_enabled:
        raise AIError("AI_DISABLED")
    if settings.ai_provider == "zhida":
        from app.advice.zhida_provider import generate_zhida
        return generate_zhida(settings, messages, transport=transport)
    if settings.ai_model not in {"deepseek-flash", "deepseek-v4-pro"}:
        raise AIError("AI_MODEL_MISMATCH")
    key = settings.deepseek_api_key.get_secret_value().strip() if settings.deepseek_api_key else ""
    if not key:
        raise AIError("AI_MISSING_KEY")
    payload = {"model": settings.ai_model, "messages": messages,
               "response_format": {"type": "json_object"}, "thinking": {"type": "disabled"},
               "stream": False, "max_tokens": 900}
    started = time.monotonic()
    try:
        with httpx.Client(timeout=httpx.Timeout(settings.ai_timeout_seconds), follow_redirects=False,
                          transport=transport) as client:
            with client.stream("POST", ENDPOINT, json=payload,
                               headers={"Authorization": "Bearer " + key, "Accept": "application/json"}) as response:
                code = response.status_code
                if code in (401, 403):
                    raise AIError("AI_AUTH_ERROR")
                if code == 429:
                    raise AIError("AI_RATE_LIMIT")
                if code == 402:
                    raise AIError("AI_BALANCE_ERROR")
                if code != 200:
                    raise AIError("AI_HTTP_ERROR")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    if time.monotonic() - started > settings.ai_timeout_seconds:
                        raise AIError("AI_TIMEOUT")
                    raw.extend(chunk)
                    if len(raw) > MAX_BODY:
                        raise AIError("AI_RESPONSE_TOO_LARGE")
    except httpx.TimeoutException as exc:
        raise AIError("AI_TIMEOUT") from exc
    except httpx.HTTPError as exc:
        raise AIError("AI_NETWORK_ERROR") from exc
    try:
        envelope = json.loads(raw)
        choice = envelope["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise AIError("AI_INCOMPLETE")
        content = choice["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise AIError("AI_EMPTY_OUTPUT")
        return content
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise AIError("AI_BAD_ENVELOPE") from exc
