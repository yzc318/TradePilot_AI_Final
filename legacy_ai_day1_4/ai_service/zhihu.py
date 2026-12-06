"""Official Zhihu open-platform client. Its content is optional context, not rule facts."""
import json
import os
import time
import urllib.parse
import urllib.request
import urllib.error
from urllib.parse import urlparse

BASE = "https://developer.zhihu.com"
class ZhihuError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)

def _read(path, params):
    secret = os.environ.get("ZHIHU_ACCESS_SECRET", "").strip()
    if not secret:
        raise ZhihuError("ZHIHU_NOT_CONFIGURED")
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url, headers={
            "Authorization": "Bearer " + secret,
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        })
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read(262145)
            if len(raw) > 262144:
                raise ZhihuError("ZHIHU_RESPONSE_TOO_LARGE")
    except urllib.error.HTTPError as err:
        if err.code in (401, 403):
            raise ZhihuError("ZHIHU_AUTH_ERROR") from err
        if err.code == 429:
            raise ZhihuError("ZHIHU_RATE_LIMIT") from err
        raise ZhihuError("ZHIHU_HTTP_ERROR") from err
    except (TimeoutError, urllib.error.URLError, OSError) as err:
        raise ZhihuError("ZHIHU_NETWORK_ERROR") from err
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("not an object")
        code = payload.get("Code")
        if code != 0:
            if code == 20001: raise ZhihuError("ZHIHU_AUTH_ERROR")
            if code == 30001: raise ZhihuError("ZHIHU_RATE_LIMIT")
            raise ZhihuError("ZHIHU_PROVIDER_ERROR")
        return payload.get("Data")
    except (ValueError, TypeError) as err:
        raise ZhihuError("ZHIHU_BAD_RESPONSE") from err

def check_quota() -> dict:
    try:
        items = _read("/api/v1/quota", {"APIIDs": "zhihu_search"})
        if not isinstance(items, list):
            raise ZhihuError("ZHIHU_BAD_RESPONSE")
        return {
            "state": "ok",
            "quotas": [
                {"api_id": row.get("APIID"), "total": row.get("TotalQuota"),
                 "used": row.get("TotalUsed"), "remaining": row.get("RemainingQuota")}
                for row in items if isinstance(row, dict) and row.get("APIID") == "zhihu_search"
            ],
        }
    except ZhihuError as exc:
        return {"state": "unavailable", "code": exc.code, "quotas": []}

def search_experience(query: str, count: int = 3) -> dict:
    if not isinstance(query, str) or not query.strip() or len(query) > 160:
        return {"state": "unavailable", "code": "ZHIHU_INVALID_QUERY", "items": []}
    try:
        data = _read("/api/v1/content/zhihu_search",
                     {"Query": query.strip(), "Count": max(1, min(int(count), 10))})
        if not isinstance(data, dict) or not isinstance(data.get("Items"), list):
            raise ZhihuError("ZHIHU_BAD_RESPONSE")
        items = []
        for obj in data["Items"]:
            if not isinstance(obj, dict):
                continue
            url = obj.get("Url", "")
            host = urlparse(url).hostname or ""
            if urlparse(url).scheme != "https" or not (
                host == "zhihu.com" or host.endswith(".zhihu.com")
            ):
                continue
            if not isinstance(obj.get("Title"), str) or not obj["Title"].strip():
                continue
            items.append({
                "title": obj["Title"][:200],
                "excerpt": str(obj.get("ContentText") or "")[:400],
                "author": str(obj.get("AuthorName") or "未标注")[:80],
                "url": url,
                "content_type": str(obj.get("ContentType") or ""),
                "content_id": str(obj.get("ContentID") or ""),
                "edited_at_unix": obj.get("EditTime"),
                "authority_level": obj.get("AuthorityLevel"),
                "source": "知乎官方搜索 API · 用户经验（非规则依据）",
            })
        return {
            "state": "available" if items else "no_results", "code": None,
            "items": items[:count],
            "notice": "仅供参考：知乎经验不得覆盖规则状态或当作节假日/客户行为证明。",
        }
    except (ZhihuError, ValueError, TypeError) as exc:
        code = exc.code if isinstance(exc, ZhihuError) else "ZHIHU_INVALID_QUERY"
        return {"state": "unavailable", "code": code, "items": [],
                "notice": "知乎经验暂不可用，不影响展示规则判断结果。"}
