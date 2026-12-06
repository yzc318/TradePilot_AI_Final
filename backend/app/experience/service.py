import re
from threading import Lock
from datetime import datetime, timezone

from app.core.degradation import build_degradation
from app.experience.cache import TTLCache
from app.experience.demo_entries import DEMO_ENTRIES
from app.experience.schemas import ExperienceSearchRequest
from app.experience.zhihu_client import ZhihuError, search_zhihu

LOCAL_INDEX_VERSION = "experience-index-2026.11-v1"
REMOTE_INDEX_VERSION = "zhihu-official-search-v1"
INDEX_VERSION = LOCAL_INDEX_VERSION
LOCAL_STRATEGY = "COUNTRY_FILTER+KEYWORD_BIGRAM"
REMOTE_STRATEGY = "ZHIHU_OFFICIAL_SEARCH"
DEFAULT_TTL_SECONDS = 604800

_TITLE_WEIGHT = 3
_TAG_WEIGHT = 2
_SNIPPET_WEIGHT = 1
_COUNTRY_BONUS = 0.15

_LATIN = re.compile(r"[a-z0-9]{2,}")
_CJK = re.compile(r"[\u4e00-\u9fff]")

_cache: TTLCache | None = None
_public_search_lock = Lock()


def reset_cache() -> None:
    """测试与运维使用：清空进程内检索缓存。"""
    global _cache
    _cache = None


def _cache_for(ttl_seconds: int) -> TTLCache:
    global _cache
    if _cache is None or _cache.ttl_seconds != ttl_seconds:
        _cache = TTLCache(ttl_seconds)
    return _cache


def tokenize(text: str) -> list[str]:
    lowered = text.lower()
    tokens = _LATIN.findall(lowered)
    chars = _CJK.findall(lowered)
    if len(chars) == 1:
        tokens.append(chars[0])
    tokens.extend("".join(pair) for pair in zip(chars, chars[1:]))
    return list(dict.fromkeys(tokens))


def _score(tokens: list[str], entry: dict) -> tuple[float, list[str]]:
    title = entry["title"].lower()
    tags = " ".join(entry.get("tags", [])).lower()
    snippet = entry["snippet"].lower()
    matched: list[str] = []
    raw = 0
    for token in tokens:
        if token in title:
            raw += _TITLE_WEIGHT
        elif token in tags:
            raw += _TAG_WEIGHT
        elif token in snippet:
            raw += _SNIPPET_WEIGHT
        else:
            continue
        matched.append(token)
    ceiling = _TITLE_WEIGHT * len(tokens)
    return (raw / ceiling if ceiling else 0.0), matched


def _local_index_metadata() -> dict:
    return {"index_version": LOCAL_INDEX_VERSION, "strategy": LOCAL_STRATEGY, "is_demo_index": True, "entry_count": len(DEMO_ENTRIES)}


def _remote_index_metadata(entry_count: int) -> dict:
    return {"index_version": REMOTE_INDEX_VERSION, "strategy": REMOTE_STRATEGY, "is_demo_index": False, "entry_count": entry_count}


def _scope(entry: dict, country_code: str | None) -> str:
    return "COUNTRY" if country_code is not None and entry["country_code"] == country_code else "GLOBAL"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _cache_block(enabled: bool, hit: bool, ttl_seconds: int, age_seconds: int | None) -> dict:
    return {"enabled": enabled, "hit": hit, "ttl_seconds": ttl_seconds, "age_seconds": age_seconds}


def _remote_response(items: list[dict], cache_hit: bool, cache_age: int | None, ttl_seconds: int, retrieved_at: str) -> dict:
    mapped = []
    for rank, item in enumerate(items):
        mapped.append({
            "entry_id": item["entry_id"],
            "title": item["title"],
            "snippet": item["snippet"],
            "scope": "GLOBAL",
            "relevance": round(max(0.0, 1.0 - rank * 0.1), 4),
            "matched_terms": [],
            "source_name": "知乎",
            "source_type": "ZHIHU_REFERENCE",
            "source_url": item["source_url"],
            "published_at": item["published_at"],
            "retrieved_at": retrieved_at,
            "reliability": "UNVERIFIED",
        })
    return {
        "items": mapped,
        "total_candidates": len(mapped),
        "returned": len(mapped),
        "query_status": "MATCHED" if mapped else "NO_MATCH",
        "index": _remote_index_metadata(len(mapped)),
        "cache": _cache_block(True, cache_hit, ttl_seconds, cache_age),
        "degradation": build_degradation([]),
    }


def _local_response(body: ExperienceSearchRequest, reason: str, ttl_seconds: int, retrieved_at: str) -> dict:
    """知乎不可用时的内置索引兜底：仍返回可展示的经验条目，但明确标记降级。"""
    if not DEMO_ENTRIES:
        return {
            "items": [],
            "total_candidates": 0,
            "returned": 0,
            "query_status": "NO_MATCH",
            "index": _local_index_metadata(),
            "cache": _cache_block(False, False, ttl_seconds, None),
            "degradation": build_degradation(["ZHIHU_SEARCH", "EXPERIENCE_INDEX"], "EXPERIENCE_INDEX_UNAVAILABLE"),
        }

    tokens = tokenize(body.query)
    candidates = [entry for entry in DEMO_ENTRIES if body.country_code is None or entry["country_code"] in (body.country_code, None)]

    scored = []
    for entry in candidates:
        relevance, matched = _score(tokens, entry)
        if relevance <= 0:
            continue
        scope = _scope(entry, body.country_code)
        if scope == "COUNTRY":
            relevance = min(1.0, relevance + _COUNTRY_BONUS)
        scored.append((relevance, entry, matched, scope))

    query_status = "MATCHED"
    if not scored:
        fallback = [entry for entry in candidates if _scope(entry, body.country_code) == "COUNTRY"]
        if fallback:
            scored = [(0.0, entry, [], "COUNTRY") for entry in fallback]
            query_status = "FALLBACK"
        elif candidates:
            scored = [(0.0, entry, [], "GLOBAL") for entry in candidates]
            query_status = "FALLBACK"
        else:
            query_status = "NO_MATCH"

    scored.sort(key=lambda item: (-item[0], item[3] != "COUNTRY", item[1]["entry_id"]))

    items = []
    seen: set[str] = set()
    for relevance, entry, matched, scope in scored:
        if entry["title"] in seen:
            continue
        seen.add(entry["title"])
        items.append({
            "entry_id": entry["entry_id"],
            "title": entry["title"],
            "snippet": entry["snippet"],
            "scope": scope,
            "relevance": round(relevance, 4),
            "matched_terms": matched,
            "source_name": entry["source_name"],
            "source_type": "DEMO_REFERENCE",
            "is_demo": True,
            "source_url": None,
            "published_at": entry["published_at"],
            "retrieved_at": retrieved_at,
            "reliability": "UNVERIFIED",
        })
        if len(items) >= body.limit:
            break

    return {
        "items": items,
        "total_candidates": len(candidates),
        "returned": len(items),
        "query_status": query_status,
        "index": _local_index_metadata(),
        "cache": _cache_block(False, False, ttl_seconds, None),
        "degradation": build_degradation(["ZHIHU_SEARCH"], reason),
    }


def search(body: ExperienceSearchRequest, settings=None, client=None) -> dict:
    retrieved_at = _now()
    ttl_seconds = getattr(settings, "zhihu_cache_ttl_seconds", DEFAULT_TTL_SECONDS) or DEFAULT_TTL_SECONDS
    secret = ""
    if settings is not None and settings.zhihu_access_secret is not None:
        secret = settings.zhihu_access_secret.get_secret_value().strip()

    def fallback(reason):
        result = _local_response(body, reason, ttl_seconds, retrieved_at)
        if not getattr(settings, "zhihu_demo_fallback", True) or getattr(settings, "app_env", "local") == "production":
            result.update(items=[], returned=0, total_candidates=0, query_status="NO_MATCH")
        return result

    if not secret:
        return fallback("ZHIHU_NOT_CONFIGURED")

    cache = _cache_for(ttl_seconds)
    # Do not send customer identifiers, reasons or free-form notes to a third party.
    # Direct general-search requests (without customer_id) retain explicit user query.
    countries = {"US":"美国", "DE":"德国", "JP":"日本"}
    remote_query = f"{countries.get(body.country_code, '')} 外贸 跨时区 客户沟通 礼仪".strip() if body.customer_id else body.query.strip()
    from hashlib import sha256
    namespace = sha256((settings.zhihu_base_url + "|" + secret).encode()).hexdigest()
    key = f"{namespace}|{body.country_code or '-'}|{remote_query.lower()}|{body.limit}"
    cached, age = cache.get(key)
    if cached is not None:
        return _remote_response(cached, True, age, ttl_seconds, retrieved_at)

    def remote():
        return search_zhihu(
            remote_query,
            min(body.limit, settings.zhihu_search_count),
            secret,
            settings.zhihu_base_url,
            settings.zhihu_timeout_seconds,
            client=client,
        )

    try:
        if getattr(settings, "cloud_demo_public", False):
            from app.core.public_demo import take_external_budget
            from app.advice.zhida_provider import quota_rows
            from app.advice.provider import AIError
            # Fail closed on missing quota, busy service or exhausted local budget.
            if not _public_search_lock.acquire(blocking=False):
                return fallback("ZHIHU_RATE_LIMIT")
            try:
                cached, age = cache.get(key)
                if cached is not None:
                    return _remote_response(cached, True, age, ttl_seconds, retrieved_at)
                if not take_external_budget(settings, "search", settings.public_demo_search_24h_limit):
                    return fallback("ZHIHU_RATE_LIMIT")
                try:
                    rows = quota_rows(secret, min(3.0, settings.zhihu_timeout_seconds))
                except AIError:
                    return fallback("ZHIHU_RATE_LIMIT")
                remaining = [row.get("RemainingQuota") for row in rows if row.get("APIID") == "zhihu_search"]
                if len(remaining) != 1 or type(remaining[0]) is not int or remaining[0] <= 0:
                    return fallback("ZHIHU_RATE_LIMIT")
                items = remote()
                if items:
                    cache.set(key, items)
            finally:
                _public_search_lock.release()
        else:
            items = remote()
    except ZhihuError as exc:
        return fallback(exc.code)

    if items:
        cache.set(key, items)
    return _remote_response(items, False, 0, ttl_seconds, retrieved_at)
