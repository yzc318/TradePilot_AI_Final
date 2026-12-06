"""知乎官方开放平台检索客户端。

只把返回内容当作可追溯的沟通经验，不作为节假日或客户行为事实。
任何失败都必须转成 ZhihuError，由上层降级到内置索引，不得中断主流程。
"""

from datetime import datetime, timezone
from hashlib import md5
from urllib.parse import urlparse

import httpx

SEARCH_PATH = "/api/v1/content/zhihu_search"
MAX_RESPONSE_BYTES = 262144


class ZhihuError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _host_allowed(url: str) -> bool:
    try:
        parts = urlparse(url)
        host = (parts.hostname or "").lower()
        return parts.scheme == "https" and not parts.username and not parts.password and parts.port in (None,443) and (host == "zhihu.com" or host.endswith(".zhihu.com"))
    except ValueError:
        return False


def _published_at(value) -> str | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    except (OverflowError, OSError, ValueError):
        return None


def _normalize(raw: dict) -> dict | None:
    url = raw.get("Url")
    title = raw.get("Title")
    if not isinstance(url, str) or not _host_allowed(url):
        return None
    if not isinstance(title, str) or not title.strip():
        return None
    content_id = str(raw.get("ContentID") or "").strip()
    return {
        "entry_id": f"zhihu_{content_id}" if content_id else f"zhihu_{md5(url.encode('utf-8')).hexdigest()[:12]}",
        "title": title.strip()[:200],
        "snippet": str(raw.get("ContentText") or "").strip()[:400],
        "source_url": url,
        "published_at": _published_at(raw.get("EditTime")),
        "author": str(raw.get("AuthorName") or "未标注")[:80],
    }


def search_zhihu(query: str, count: int, secret: str, base_url: str, timeout: float, client: httpx.Client | None = None) -> list[dict]:
    if not query.strip() or len(query) > 160:
        raise ZhihuError("ZHIHU_INVALID_QUERY")
    if not secret:
        raise ZhihuError("ZHIHU_NOT_CONFIGURED")

    owns_client = client is None
    http = client or httpx.Client(timeout=httpx.Timeout(timeout), follow_redirects=False)
    try:
        response = http.get(
            base_url + SEARCH_PATH,
            params={"Query": query.strip(), "Count": max(1, min(int(count), 10))},
            headers={
                "Authorization": f"Bearer {secret}",
                "X-Request-Timestamp": str(int(datetime.now(tz=timezone.utc).timestamp())),
                "Accept": "application/json",
            },
        )
    except httpx.TimeoutException as exc:
        raise ZhihuError("ZHIHU_TIMEOUT") from exc
    except httpx.RequestError as exc:
        raise ZhihuError("ZHIHU_NETWORK_ERROR") from exc
    finally:
        if owns_client:
            http.close()

    if len(response.content) > MAX_RESPONSE_BYTES:
        raise ZhihuError("ZHIHU_RESPONSE_TOO_LARGE")
    if response.status_code in (401, 403):
        raise ZhihuError("ZHIHU_AUTH_ERROR")
    if response.status_code == 429:
        raise ZhihuError("ZHIHU_RATE_LIMIT")
    if response.status_code != 200:
        raise ZhihuError("ZHIHU_PROVIDER_ERROR")

    try:
        payload = response.json()
    except ValueError as exc:
        raise ZhihuError("ZHIHU_BAD_RESPONSE") from exc
    if not isinstance(payload, dict):
        raise ZhihuError("ZHIHU_BAD_RESPONSE")
    code = payload.get("Code")
    if code != 0:
        if code == 20001:
            raise ZhihuError("ZHIHU_AUTH_ERROR")
        if code == 30001:
            raise ZhihuError("ZHIHU_RATE_LIMIT")
        raise ZhihuError("ZHIHU_PROVIDER_ERROR")
    data = payload.get("Data")
    if not isinstance(data, dict) or not isinstance(data.get("Items"), list):
        raise ZhihuError("ZHIHU_BAD_RESPONSE")

    items: list[dict] = []
    for raw in data["Items"]:
        if not isinstance(raw, dict):
            continue
        normalized = _normalize(raw)
        if normalized is not None:
            items.append(normalized)
    return items[:count]
