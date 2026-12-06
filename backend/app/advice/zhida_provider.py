"""Official Zhida adapter. No customer identifiers, raw notes or timestamps are added to messages.
Local SQLite records attempts before the POST so restarts and timeouts do not reset the budget.
No retries, no silent switch to a paid provider, and fail closed if quota is unavailable.
"""
import json
import logging
import re
import sqlite3
import time
from pathlib import Path
from contextlib import closing

import httpx
from sqlalchemy.engine import make_url
from app.core.config import Settings
from app.advice.provider import AIError, MAX_BODY

ENDPOINT = "https://developer.zhihu.com/v1/chat/completions"
QUOTA_ENDPOINT = "https://developer.zhihu.com/api/v1/quota"
ROLLING_SECONDS = 86400
# Longer than the normal HTTP deadline. After a crash a reservation still counts for 24h.
PENDING_SECONDS = 120
logger = logging.getLogger(__name__)


def headers(secret: str) -> dict:
    return {"Authorization": "Bearer " + secret, "X-Request-Timestamp": str(int(time.time())),
            "Accept": "application/json", "Content-Type": "application/json"}


def _read_response(response, started, timeout):
    raw = bytearray()
    for chunk in response.iter_bytes():
        if time.monotonic() - started > timeout:
            raise AIError("AI_TIMEOUT")
        raw.extend(chunk)
        if len(raw) > MAX_BODY:
            raise AIError("AI_RESPONSE_TOO_LARGE")
    return bytes(raw)


def quota_rows(secret: str, timeout: float = 3.0, transport=None) -> list[dict]:
    """Read only official free quota. Does not call a business endpoint."""
    if not secret:
        raise AIError("AI_MISSING_KEY")
    try:
        started = time.monotonic()
        with httpx.Client(timeout=httpx.Timeout(timeout), follow_redirects=False, transport=transport) as client:
            with client.stream("GET", QUOTA_ENDPOINT, params={"APIIDs": "zhihu_search,zhida_openai"},
                               headers=headers(secret)) as response:
                if response.status_code in (401, 403):
                    raise AIError("AI_AUTH_ERROR")
                if response.status_code == 429:
                    raise AIError("AI_RATE_LIMIT")
                if response.status_code != 200:
                    raise AIError("AI_ZHIDA_QUOTA_UNAVAILABLE")
                raw = _read_response(response, started, timeout)
        data = json.loads(raw)
        if data.get("Code") == 20001:
            raise AIError("AI_AUTH_ERROR")
        if data.get("Code") == 30001:
            raise AIError("AI_RATE_LIMIT")
        if data.get("Code") != 0 or not isinstance(data.get("Data"), list):
            raise AIError("AI_ZHIDA_QUOTA_UNAVAILABLE")
        return [{k: row.get(k) for k in ("APIID", "TotalQuota", "TotalUsed", "RemainingQuota")}
                for row in data["Data"] if isinstance(row, dict) and row.get("APIID") in {"zhida_openai", "zhihu_search"}]
    except AIError:
        raise
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        raise AIError("AI_ZHIDA_QUOTA_UNAVAILABLE") from exc


def _ledger(settings):
    # Shared by the databases in this data directory; no secrets or prompts are written here.
    db = Path(make_url(settings.database_url).database)
    return db.parent / "zhida_usage.sqlite3"


def _connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=0.5)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY, attempted_at REAL NOT NULL, finished_at REAL)")
        con.commit()
        return con
    except Exception:
        con.close()
        raise


def local_usage(settings):
    """Inspect the same rolling ledger used by reservations. Do not create/modify it."""
    path = _ledger(settings)
    try:
        if not path.exists():
            return 0
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.5)) as con:
            count = con.execute("SELECT COUNT(*) FROM attempts WHERE attempted_at > ?",
                                (time.time() - ROLLING_SECONDS,)).fetchone()[0]
            return int(count)
    except (sqlite3.Error, OSError, ValueError):
        return None


def _reserve(settings, secret, transport):
    if settings.zhida_local_24h_limit == 0:
        raise AIError("AI_ZHIDA_LOCAL_LIMIT")
    path = _ledger(settings)
    try:
        with closing(_connect(path)) as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()
            con.execute("DELETE FROM attempts WHERE attempted_at <= ?", (now - ROLLING_SECONDS,))
            count = con.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
            if count >= settings.zhida_local_24h_limit:
                raise AIError("AI_ZHIDA_LOCAL_LIMIT")
            if con.execute("SELECT 1 FROM attempts WHERE finished_at IS NULL AND attempted_at > ? LIMIT 1", (now - PENDING_SECONDS,)).fetchone():
                raise AIError("AI_ZHIDA_BUSY")
            # Serialize preflight and reserve; do not race another local worker for the last call.
            if settings.cloud_demo_public:
                from app.core.public_demo import take_external_budget
                if not take_external_budget(settings, "zhida_preflight", 200):
                    raise AIError("AI_RATE_LIMIT")
            rows = quota_rows(secret, min(3.0, settings.ai_timeout_seconds), transport)
            rows = [row for row in rows if row["APIID"] == "zhida_openai"]
            if len(rows) != 1:
                raise AIError("AI_ZHIDA_QUOTA_UNAVAILABLE")
            remaining = rows[0]["RemainingQuota"]
            if type(remaining) is not int:
                raise AIError("AI_ZHIDA_QUOTA_UNAVAILABLE")
            if remaining <= 0:
                raise AIError("AI_ZHIDA_QUOTA_EXHAUSTED")
            record_id = con.execute("INSERT INTO attempts(attempted_at) VALUES (?)", (time.time(),)).lastrowid
            con.commit()  # Persist before starting the actual request, even if the process later crashes.
            return path, record_id
    except AIError:
        raise
    except (sqlite3.Error, OSError) as exc:
        raise AIError("AI_ZHIDA_LEDGER_UNAVAILABLE") from exc


def _finish(path, record_id):
    try:
        with closing(_connect(path)) as con:
            con.execute("UPDATE attempts SET finished_at=? WHERE id=?", (time.time(), record_id))
            con.commit()
    except (sqlite3.Error, OSError):
        # Reservation remains counted; fail closed for concurrent attempts for PENDING_SECONDS.
        pass


def _provider_error(status, raw):
    code = None
    try:
        data = json.loads(raw)
        code = (data.get("error") or {}).get("code")
    except (ValueError, TypeError, AttributeError):
        pass
    if code == "model_not_found":
        return "AI_MODEL_NOT_FOUND"
    if status in (401, 403):
        return "AI_AUTH_ERROR"
    if status == 429:
        return "AI_RATE_LIMIT"
    if status == 402:
        return "AI_BALANCE_ERROR"
    if status != 200 or code:
        return "AI_HTTP_ERROR"
    return None


def generate_zhida(settings: Settings, messages: list[dict], transport=None) -> str:
    secret = settings.zhihu_access_secret.get_secret_value().strip() if settings.zhihu_access_secret else ""
    if not secret:
        raise AIError("AI_MISSING_KEY")
    if settings.ai_model not in {"zhida-fast-1p5", "zhida-thinking-1p5"}:
        # Only use models documented to support role/content context.
        raise AIError("AI_MODEL_MISMATCH")
    from app.advice.zhida_choice import prepare, resolve
    messages, choice_context = prepare(messages)
    from app.advice.zhida_normalize import candidate_context, normalize_choice
    candidates = candidate_context(messages)
    if candidates is not None:
        # Repeat the final-answer contract in the user turn, not just the system turn.
        data = json.loads(messages[1]["content"])
        ids = "/".join(candidates)
        task = ("这是候选方案选择任务，不是知乎搜索问答。先前业务事实约束仍有效，输出格式以此处为准。根据输入选择一个现有编号（" + ids +
                "）。可以简短说明选择理由，最后另起一行输出 TP_CHOICE=所选大写编号。"
                "不得引入外部事实、价格、时间、规则状态、链接或虚构引用，不要给出多个选择。")
        data["selection_task"] = task
        messages = [{**messages[0], "content": messages[0]["content"] + "\n" + task},
                    {**messages[1], "content": json.dumps(data, ensure_ascii=False)}]
    path, record_id = _reserve(settings, secret, transport)
    payload = {"model": settings.ai_model, "messages": messages, "stream": False}
    try:
        started = time.monotonic()
        with httpx.Client(timeout=httpx.Timeout(settings.ai_timeout_seconds), follow_redirects=False, transport=transport) as client:
            with client.stream("POST", ENDPOINT, json=payload, headers=headers(secret)) as response:
                status = response.status_code
                raw = _read_response(response, started, settings.ai_timeout_seconds)
        error = _provider_error(status, raw)
        if error:
            raise AIError(error)
        try:
            envelope = json.loads(raw)
            choice = envelope["choices"][0]
            content = choice["message"]["content"]
            if choice.get("finish_reason") != "stop":
                if candidates is not None and isinstance(content, str) and content.strip():
                    from app.advice.zhida_diagnostics import record_response
                    record_response(settings, messages, candidates, content, "incomplete_final_response", None, False)
                raise AIError("AI_INCOMPLETE")
            if not isinstance(content, str) or not content.strip():
                if candidates is not None:
                    from app.advice.zhida_diagnostics import record_response
                    record_response(settings, messages, candidates, "", "empty_final_response", None, False)
                raise AIError("AI_EMPTY_OUTPUT")
            # Accept a single JSON fence only; the existing strict whitelist validator still runs.
            content = content.strip()
            match = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", content, flags=re.DOTALL | re.IGNORECASE)
            content = match.group(1).strip() if match else content
            if candidates is not None:
                selected, shape = normalize_choice(content, candidates)
                from app.advice.zhida_diagnostics import record_response
                if selected is None and choice_context is not None:
                    try:
                        resolved = resolve(content, choice_context)
                    except AIError:
                        pass
                    else:
                        record_response(settings, messages, candidates, content, "approved_full_object", None, True)
                        return resolved
                record_response(settings, messages, candidates, content, shape, selected, selected is not None)
                if selected is not None:
                    logger.info("Zhida candidate accepted; format=%s chars=%d", shape, len(content))
                    content = json.dumps({"choice": selected})
                else:
                    logger.warning("Zhida candidate format unrecognized; format=%s chars=%d", shape, len(content))
                    raise AIError("AI_BAD_OUTPUT")
            return resolve(content, choice_context)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            raise AIError("AI_BAD_ENVELOPE") from exc
    except httpx.TimeoutException as exc:
        raise AIError("AI_TIMEOUT") from exc
    except httpx.HTTPError as exc:
        raise AIError("AI_NETWORK_ERROR") from exc
    finally:
        _finish(path, record_id)
