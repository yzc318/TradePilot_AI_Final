import json
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Request
from pydantic import ValidationError
from sqlalchemy import func, select

from app.advice import provider
from app.core.config import ROOT, Settings
from app.core.database import Database
from app.core.errors import AppError
from app.core.initialize import initialize_database
from app.core.models import Inquiry, JudgmentHistory
from app.inquiries.router import create_inquiry, get_inquiry, list_inquiries
from app.inquiries.schemas import InquiryRequest, InquiryResult
from app.knowledge.repository import KnowledgeRepository
from app.main import create_app

SAMPLES = json.loads((ROOT.parent / "fixtures" / "day12_inquiries.json").read_text(encoding="utf-8"))


def body(sample, **overrides):
    return InquiryRequest.model_validate({
        "submission_id": uuid4(),
        **{key: sample[key] for key in ("customer_id", "original_text", "beijing_datetime")},
        **overrides,
    })


@pytest.fixture
def context(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'day12.db').as_posix()}")
    database = Database(settings.database_url)
    try:
        initialize_database(database, True)
        app = create_app(settings)
        request = Request({"type": "http", "app": app, "headers": []})
        request.state.request_id = "test-inquiry"
        yield database, request
    finally:
        database.dispose()


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda sample: sample["id"])
def test_demo_scenarios_and_history(context, sample):
    database, request = context
    submitted = body(sample)
    with database.session_factory() as session:
        result = InquiryResult.model_validate(create_inquiry(submitted, request, session)["data"])
        for field, value in sample["expected_fields"].items():
            assert getattr(result.analysis.fields, field) == value
        assert result.timing.status == sample["expected_status"]
        assert result.analysis.generation_source == "TEMPLATE"
        assert result.analysis.reply
        assert result.original_text == sample["original_text"]
        if sample["id"] == "sample":
            assert result.analysis.fields.quantity is None
        assert create_inquiry(submitted, request, session)["data"]["timing"]["check_id"] == result.timing.check_id
        assert session.scalar(select(func.count()).select_from(JudgmentHistory)) == 1
        with pytest.raises(AppError, match="已用于其他询盘"):
            create_inquiry(submitted.model_copy(update={"original_text": "其他询盘"}), request, session)

    with database.session_factory() as session:
        saved = InquiryResult.model_validate(get_inquiry(result.inquiry_id, request, session)["data"])
        assert saved == result
        assert list_inquiries(request, session, "missing")["data"]["total"] == 0
        assert list_inquiries(request, session, result.customer_id)["data"]["items"][0]["inquiry_id"] == result.inquiry_id


def test_ai_choice_validated_and_only_generic_data_sent(context, monkeypatch):
    database, request = context
    sample = SAMPLES[0]
    with database.session_factory() as session:
        KnowledgeRepository(session).create({
            "title": "报价参考", "category": "报价", "content": "报价先核对规格和数量。",
            "source_name": "示例说明", "source_url": None, "tags": [], "is_demo": True,
        })

        def choose_reply(settings, messages):
            payload = messages[1]["content"]
            assert all(value not in payload for value in ("铝合金支架", "USD 2.30", "500 件", "2026-11-25"))
            return '{"choice":"B"}'

        monkeypatch.setattr(provider, "generate_json", choose_reply)
        ai = InquiryResult.model_validate(create_inquiry(body(sample, use_ai=True), request, session)["data"])
        assert ai.analysis.generation_source == "AI"
        assert ai.analysis.reply.startswith("您好，已收到您的需求。")
        assert ai.analysis.knowledge_refs[0].snippet == "报价先核对规格和数量。"

        monkeypatch.setattr(provider, "generate_json", lambda *_: '{"choice":"A","status":"RED"}')
        fallback = InquiryResult.model_validate(create_inquiry(body(sample, use_ai=True), request, session)["data"])
        assert fallback.analysis.generation_source == "TEMPLATE"
        assert fallback.analysis.fallback_code == "AI_BAD_OUTPUT"
        assert fallback.timing.status == ai.timing.status == "BLUE"


def test_invalid_input_and_conflicting_email_details(context):
    database, request = context
    with pytest.raises(ValidationError):
        body(SAMPLES[0], beijing_datetime="2026-02-30T09:00")
    with database.session_factory() as session:
        with pytest.raises(AppError) as error:
            create_inquiry(body(SAMPLES[0], customer_id="missing"), request, session)
        assert error.value.status_code == 404
        assert session.scalar(select(func.count()).select_from(Inquiry)) == 0
        assert session.scalar(select(func.count()).select_from(JudgmentHistory)) == 0
        text = "Please quote these. Qty to be confirmed.\nQuantity: 500 pcs\nQuantity: 600 pcs\n> Product: previously requested only"
        result = InquiryResult.model_validate(create_inquiry(body(SAMPLES[0], original_text=text), request, session)["data"])
        assert result.analysis.fields.product is None
        assert result.analysis.fields.quantity is None
        assert "quantity" in result.analysis.pending


def test_upgrade_from_rc51_and_openapi(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{(tmp_path / 'rc51.db').as_posix()}")
    database = Database(settings.database_url)
    try:
        config = Config(str(ROOT / "alembic.ini"))
        with database.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0006")
        initialize_database(database, False)
        with database.session_factory() as session:
            assert session.scalar(select(func.count()).select_from(Inquiry)) == 0
        app = create_app(settings)
        assert {"get", "post"} <= set(app.openapi()["paths"]["/api/inquiries"])
        assert any(getattr(route, "path", "") == "/inquiries" for route in app.routes)
    finally:
        database.dispose()
