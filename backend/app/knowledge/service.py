from app.core.errors import KnowledgeDocumentNotFound
from app.knowledge.repository import KnowledgeRepository, ascii_lower, _terms
from app.knowledge.prompt import PROMPT_VERSION, messages_for, choose
from hashlib import sha256
import json
from app.knowledge.schemas import KnowledgeDocumentCreate, KnowledgeDocumentPatch, KnowledgeSearchRequest


def create_document(repository: KnowledgeRepository, body: KnowledgeDocumentCreate) -> dict:
    return repository.create(body.model_dump())


def get_document(repository: KnowledgeRepository, document_id: str) -> dict:
    document = repository.get(document_id)
    if document is None:
        raise KnowledgeDocumentNotFound()
    return document


def list_documents(repository: KnowledgeRepository, keyword: str | None, category: str | None, page: int, page_size: int) -> dict:
    items, total = repository.list(keyword=keyword, category=category, page=page, page_size=page_size)
    return {"items": items, "page": page, "page_size": page_size, "total": total}


def replace_document(repository: KnowledgeRepository, document_id: str, body: KnowledgeDocumentCreate) -> dict:
    return _update(repository, document_id, body.model_dump())


def patch_document(repository: KnowledgeRepository, document_id: str, body: KnowledgeDocumentPatch) -> dict:
    return _update(repository, document_id, body.model_dump(exclude_unset=True))


def _update(repository: KnowledgeRepository, document_id: str, changes: dict) -> dict:
    document = repository.update(document_id, changes)
    if document is None:
        raise KnowledgeDocumentNotFound()
    return document


def delete_document(repository: KnowledgeRepository, document_id: str) -> dict:
    if not repository.delete(document_id):
        raise KnowledgeDocumentNotFound()
    return {"document_id": document_id, "deleted": True}


def search_documents(repository: KnowledgeRepository, body: KnowledgeSearchRequest) -> dict:
    items, total = repository.search(body.keyword, category=body.category, limit=body.limit)
    return {
        "keyword": body.keyword,
        "total": total,
        "returned": len(items),
        "query_status": "MATCHED" if items else "NO_MATCH",
        "items": [_search_item(item, body.keyword) for item in items],
    }


def _search_item(document: dict, keyword: str) -> dict:
    content = document["content"]
    start, end = _snippet_bounds(content, keyword)
    snippet = content[start:end]
    matched = [term for term in _terms(keyword) if ascii_lower(term) in ascii_lower(snippet)]
    # Version + position + actual excerpt make the reference traceable, not a model-provided ID.
    identity = [document["document_id"], document["updated_at"], start, end, snippet]
    citation_id = "kb_ref_" + sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()[:24]
    return {
        "document_id": document["document_id"],
        "source_id": document["document_id"],
        "citation_id": citation_id,
        "updated_at": document["updated_at"],
        "title": document["title"],
        "category": document["category"],
        "snippet": snippet,
        "snippet_start": start,
        "snippet_end": end,
        "match_in_content": bool(matched),
        "matched_terms": matched,
        "source_name": document["source_name"],
        "source_url": document["source_url"],
        "tags": document["tags"],
        "score": document["score"],
        "is_demo": document["is_demo"],
    }


def _snippet_bounds(content: str, keyword: str, size: int = 240) -> tuple[int, int]:
    # Exact Python Unicode character offsets; no invented ellipsis inside source text.
    lower = ascii_lower(content)
    terms = [ascii_lower(term) for term in _terms(keyword)]
    positions = [lower.find(term) for term in terms]
    found = [pos for pos in positions if pos >= 0]
    start = max(0, min(found) - 30) if found else 0
    return start, min(len(content), start + size)


def ask_documents(repository, body, settings):
    """Local original-text answers, optional explicit demo-only model selection."""
    from app.advice.provider import generate_json, AIError
    search = search_documents(repository, body)
    items = search["items"]
    result = {"keyword": body.keyword, "answer": "", "citations": [], "generation_source": "NONE", "fallback_code": None, "prompt_version": PROMPT_VERSION}
    if not items:
        return {**result, "answer": "知识库未找到相关资料。请尝试更短的关键词或补充资料。", "fallback_code": "NO_MATCH"}
    chosen = [item for item in items if item["match_in_content"]][:3]
    if not chosen:
        return {**result, "answer": "仅标题、分类或标签命中，正文缺乏相关片段。请查看检索资料或补充正文，暂不作答。", "fallback_code": "NO_BODY_MATCH"}
    source = "EXTRACTIVE"
    fallback = None
    if body.use_ai:
        # The API opt-in authorizes transmitting the keyword and selected DEMO excerpts only.
        # When any returned hit is non-demo, do not send anything outside the system.
        if not all(item["is_demo"] for item in items):
            fallback = "PRIVATE_DOCUMENTS_LOCAL_ONLY"
        elif not settings.ai_enabled:
            fallback = "AI_DISABLED"
        else:
            try:
                candidates = {chr(65+i): {"title": item["title"], "excerpt": item["snippet"]} for i,item in enumerate(chosen)}
                raw = generate_json(settings, messages_for(body.keyword, candidates))
                selection = choose(raw, candidates)
                chosen = [chosen[ord(selection)-65]]
                source = "AI"
            except AIError as exc:
                fallback = exc.code
            except Exception:
                # A provider bug should not break already-valid local evidence. No raw provider logging.
                fallback = "AI_UNAVAILABLE"
    # No model output is rendered as a business fact, URL, citation ID or original excerpt.
    answer = "\n".join(f"[{i+1}] {item['snippet']}" for i,item in enumerate(chosen))
    return {**result, "answer": answer, "citations": chosen, "generation_source": source, "fallback_code": fallback}


def ai_status(settings, refresh_quota=False):
    from app.advice.provider import AIError
    from app.advice.zhida_provider import quota_rows, local_usage
    local_used = local_usage(settings)
    secret = settings.zhihu_access_secret.get_secret_value().strip() if settings.zhihu_access_secret else ""
    key = settings.deepseek_api_key.get_secret_value().strip() if settings.deepseek_api_key else ""
    result = {"ai_enabled": settings.ai_enabled, "ai_provider": settings.ai_provider,
              "ai_model": settings.ai_model, "ai_key_configured": bool(secret if settings.ai_provider == "zhida" else key),
              "zhihu_key_configured": bool(secret), "zhida_local_24h_limit": settings.zhida_local_24h_limit,
              "zhida_local_used": local_used,
              "zhida_local_remaining": None if local_used is None else max(0, settings.zhida_local_24h_limit - local_used),
              "zhida_total": None, "zhihu_search_total": None,
              "quota_status": "NOT_REQUESTED", "zhihu_search_remaining": None, "zhida_remaining": None, "fallback_code": None}
    if refresh_quota:
        try:
            if settings.cloud_demo_public:
                from app.core.public_demo import take_external_budget
                if not take_external_budget(settings, "quota_status", 120):
                    raise AIError("AI_RATE_LIMIT")
            rows = quota_rows(secret, min(3.0, settings.zhihu_timeout_seconds))
            for apiid, field in [("zhihu_search", "zhihu_search_remaining"), ("zhida_openai", "zhida_remaining")]:
                matches = [r.get("RemainingQuota") for r in rows if r.get("APIID") == apiid]
                if len(matches) == 1 and type(matches[0]) is int and matches[0] >= 0:
                    result[field] = matches[0]
                totals = [r.get("TotalQuota") for r in rows if r.get("APIID") == apiid]
                if len(totals) == 1 and type(totals[0]) is int and totals[0] >= 0:
                    result["zhida_total" if apiid == "zhida_openai" else "zhihu_search_total"] = totals[0]
            if result["zhida_remaining"] is None:
                raise AIError("AI_ZHIDA_QUOTA_UNAVAILABLE")
            result["quota_status"] = "AVAILABLE"
        except AIError as exc:
            result.update(quota_status="UNAVAILABLE", fallback_code=exc.code)
        except Exception:
            result.update(quota_status="UNAVAILABLE", fallback_code="AI_ZHIDA_QUOTA_UNAVAILABLE")
    return result
