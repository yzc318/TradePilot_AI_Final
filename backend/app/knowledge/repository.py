from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.models import KnowledgeDocument


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_dict(row: KnowledgeDocument) -> dict:
    return {
        "document_id": row.id,
        "title": row.title,
        "category": row.category,
        "content": row.content,
        "source_name": row.source_name,
        "source_url": row.source_url,
        "tags": list(row.tags or []),
        "is_demo": row.is_demo,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _terms(keyword: str) -> list[str]:
    # All supplied terms are required; do not silently drop the sixth term.
    return list(dict.fromkeys(keyword.split()))


def _literal_match(column, term: str):
    # SQLite instr is literal: percent, underscore and backslash are not wildcards.
    # SQLite lower() handles ASCII; Chinese text is matched literally.
    return func.instr(func.lower(column), func.lower(term)) > 0


def _keyword_condition(keyword: str):
    conditions = []
    tags = func.json_each(KnowledgeDocument.tags).table_valued("value", joins_implicitly=True)
    for term in _terms(keyword):
        tag_match = select(1).select_from(tags).where(_literal_match(tags.c.value, term)).correlate(KnowledgeDocument).exists()
        conditions.append(or_(
            _literal_match(KnowledgeDocument.title, term),
            _literal_match(KnowledgeDocument.content, term),
            _literal_match(KnowledgeDocument.category, term),
            tag_match,
        ))
    return and_(*conditions) if conditions else None


def ascii_lower(value: str) -> str:
    # Match SQLite lower() without changing character offsets.
    return value.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))


def _score(doc: dict, terms: list[str]) -> float:
    score = 0.0
    for raw in terms:
        term = ascii_lower(raw)
        if term in ascii_lower(doc["title"]):
            score += 3
        if term in ascii_lower(doc["category"]):
            score += 1
        if term in ascii_lower(doc["content"]):
            score += 1
        if any(term in ascii_lower(tag) for tag in doc["tags"]):
            score += 2
    return score


class KnowledgeRepository:
    def __init__(self, session: Session):
        self.session = session

    def create(self, data: dict) -> dict:
        now = _utc_now()
        row = KnowledgeDocument(id=f"kb_{uuid4().hex}", created_at=now, updated_at=now, **data)
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return _to_dict(row)

    def get(self, document_id: str) -> dict | None:
        row = self.session.get(KnowledgeDocument, document_id)
        return _to_dict(row) if row else None

    def list(self, keyword: str | None, category: str | None, page: int, page_size: int) -> tuple[list[dict], int]:
        stmt = select(KnowledgeDocument)
        count_stmt = select(func.count()).select_from(KnowledgeDocument)
        if keyword and keyword.strip():
            condition = _keyword_condition(keyword)
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)
        if category:
            stmt = stmt.where(KnowledgeDocument.category == category)
            count_stmt = count_stmt.where(KnowledgeDocument.category == category)
        total = self.session.scalar(count_stmt) or 0
        rows = self.session.scalars(
            stmt.order_by(KnowledgeDocument.updated_at.desc(), KnowledgeDocument.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return [_to_dict(row) for row in rows], total

    def update(self, document_id: str, changes: dict) -> dict | None:
        row = self.session.get(KnowledgeDocument, document_id)
        if row is None:
            return None
        for key, value in changes.items():
            setattr(row, key, value)
        row.updated_at = _utc_now()
        self.session.commit()
        self.session.refresh(row)
        return _to_dict(row)

    def delete(self, document_id: str) -> bool:
        row = self.session.get(KnowledgeDocument, document_id)
        if row is None:
            return False
        self.session.delete(row)
        self.session.commit()
        return True

    def search(self, keyword: str, category: str | None, limit: int) -> tuple[list[dict], int]:
        stmt = select(KnowledgeDocument).where(_keyword_condition(keyword))
        if category:
            stmt = stmt.where(KnowledgeDocument.category == category)
        rows = self.session.scalars(stmt).all()
        terms = _terms(keyword)
        scored = []
        for row in rows:
            doc = _to_dict(row)
            doc["score"] = _score(doc, terms)
            scored.append(doc)
        scored.sort(key=lambda item: (item["score"], item["updated_at"], item["document_id"]), reverse=True)
        return scored[:limit], len(scored)
