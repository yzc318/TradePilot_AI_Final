"""降级链路统一登记：哪些外部能力可以降级、降级原因如何表述。"""

SERVICES = frozenset({"AI_SERVICE", "EXPERIENCE_INDEX", "ZHIHU_SEARCH"})

REASONS = frozenset({
    "AI_SERVICE_UNAVAILABLE",
    "AI_OUTPUT_REJECTED",
    "EXPERIENCE_INDEX_UNAVAILABLE",
    "ZHIHU_NOT_CONFIGURED",
    "ZHIHU_TIMEOUT",
    "ZHIHU_AUTH_ERROR",
    "ZHIHU_RATE_LIMIT",
    "ZHIHU_NETWORK_ERROR",
    "ZHIHU_BAD_RESPONSE",
    "ZHIHU_RESPONSE_TOO_LARGE",
    "ZHIHU_PROVIDER_ERROR",
    "ZHIHU_INVALID_QUERY",
})


def build_degradation(services_unavailable: list[str] | None = None, reason: str | None = None) -> dict:
    services = [name for name in (services_unavailable or []) if name in SERVICES]
    if reason is not None and reason not in REASONS:
        raise ValueError(f"未登记的降级原因：{reason}")
    return {
        "is_degraded": bool(services),
        "services_unavailable": services,
        "reason": reason if services else None,
    }
