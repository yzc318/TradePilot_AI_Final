import base64
import binascii
from urllib.parse import urlsplit
import hmac
import re
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware

from app.core.config import ROOT, Settings
from app.core.database import Database
from app.core.errors import AppError
from app.core.initialize import initialize_database
from app.core.logging import configure_logging
from app.core.public_demo import DemoSessions, PublicBodyLimit, COOKIE, WRITE_METHODS
from app.core.responses import ErrorResponse, failure, success
from app.advice.router import router as advice_router
from app.customers.router import router as customers_router
from app.experience.router import router as experience_router
from app.knowledge.router import router as knowledge_router
from app.deal_reviews import router as deal_reviews_router
from app.inquiries.router import router as inquiries_router
from app.inquiries.legacy import router as legacy_inquiries_router
from app.market.router import router as market_router
from app.quotes.router import router as quotes_router
from app.memory.router import router as memory_router
from app.rules.reason_codes import RULE_VERSION
from app.timing.router import router as timing_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logger = configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if settings.cloud_demo_public:
            sessions = DemoSessions(settings)
            application.state.demo_sessions = sessions
            application.state.database = sessions.template
            try:
                yield
            finally:
                sessions.close()
        else:
            database = Database(settings.database_url)
            application.state.database = database
            try:
                initialize_database(database, settings.seed_demo_data)
                yield
            finally:
                database.ready = False
                database.dispose()

    application = FastAPI(
        title="TradePilot AI · 联合演示版",
        version="1.0.0",
        description="提供客户与联系时机规则、知识库、询盘、报价和海外商务情报。报价以可比记录或明确标注的样本计算。",
        lifespan=lifespan,
        responses={status: {"model": ErrorResponse} for status in (401, 404, 405, 422, 500, 503)},
        docs_url="/docs" if settings.app_env == "local" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.app_env == "local" else None,
    )
    application.state.settings = settings

    def error_response(request: Request, status: int, message: str, error_code: str, details=None, retryable=False):
        request_id = getattr(request.state, "request_id", "")
        logger.warning(
            "request_failed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": status,
                "error_code": error_code,
                "error_type": error_code,
            },
        )
        return JSONResponse(status_code=status, content=failure(error_code, message, request_id=request_id, details=details, retryable=retryable))

    @application.exception_handler(AppError)
    async def application_error(request: Request, exc: AppError):
        return error_response(request, exc.status_code, exc.message, exc.error_code, exc.details, exc.retryable)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(part) for part in error["loc"] if part not in {"body", "query", "path"}), "message": error["msg"], "type": error["type"]} for error in exc.errors()]
        known_codes = {"INVALID_TIMEZONE", "INVALID_DATETIME", "INVALID_REGION", "TIMEZONE_CONFLICT", "OFFSET_MISMATCH"}
        code = next((error["type"] for error in exc.errors() if error["type"] in known_codes), "VALIDATION_ERROR")
        field = errors[0]["field"] or {"OFFSET_MISMATCH": "scheduled_at", "TIMEZONE_CONFLICT": "customer_timezone", "INVALID_DATETIME": "scheduled_at"}.get(code, "request")
        details = {"field": field, "errors": errors}
        return error_response(request, 422, "请求参数不合法，请检查字段和时间格式", code, details)

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        messages = {404: "接口不存在", 405: "请求方法不允许"}
        return error_response(request, exc.status_code, messages.get(exc.status_code, "请求失败"), "HTTP_ERROR")

    @application.middleware("http")
    async def request_context(request: Request, call_next):
        incoming_id = request.headers.get("X-Request-ID", "")
        request_id = incoming_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", incoming_id) else uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            if settings.cloud_demo_public and request.url.path != "/health":
                cross_site = request.method in WRITE_METHODS and (
                    request.headers.get("Sec-Fetch-Site", "").lower() == "cross-site"
                    or (request.headers.get("Origin") and urlsplit(request.headers["Origin"]).netloc.lower() != request.headers.get("Host", "").lower())
                )
                if cross_site:
                    response = error_response(request, 403, "跨站写入请求已拒绝", "CROSS_SITE_REQUEST")
                elif request.url.path.startswith("/api/") or request.url.path in {
                    "/", "/customers", "/workspace", "/deal-reviews", "/inquiries", "/inquiries/",
                    "/market", "/market/", "/quotes", "/quotes/", "/knowledge", "/knowledge/"
                }:
                    sessions = request.app.state.demo_sessions
                    try:
                        token, entry, new = sessions.acquire(request.cookies.get(COOKIE), request.method)
                    except AppError as exc:
                        response = error_response(request, exc.status_code, exc.message, exc.error_code, retryable=exc.retryable)
                    else:
                        request.state.demo_database = entry.database
                        try:
                            response = await call_next(request)
                        finally:
                            sessions.release(entry)
                        if new:
                            response.set_cookie(COOKIE, token, max_age=settings.public_demo_session_seconds,
                                                secure=True, httponly=True, samesite="lax", path="/")
                else:
                    response = await call_next(request)
            elif settings.app_env == "cloud_demo" and request.url.path != "/health":
                # Native browser Basic Auth works for both page and same-origin API calls.
                # Cloud proxy must provide HTTPS; no credential is embedded in JS or a URL.
                raw_auth = request.headers.get("Authorization", "")
                expected = ("team:" + settings.cloud_demo_password.get_secret_value()).encode("utf-8")
                try:
                    scheme, token = raw_auth.split(" ", 1)
                    valid = scheme.lower() == "basic" and hmac.compare_digest(base64.b64decode(token, validate=True), expected)
                except (ValueError, binascii.Error):
                    valid = False
                if not valid:
                    response = error_response(request, 401, "请输入团队演示账号与密码", "UNAUTHORIZED")
                    response.headers["WWW-Authenticate"] = 'Basic realm="TradePilot Team", charset="UTF-8"'
                elif request.method in {"POST", "PUT", "PATCH", "DELETE"} and (
                    request.headers.get("Sec-Fetch-Site", "").lower() == "cross-site"
                    or (request.headers.get("Origin") and urlsplit(request.headers["Origin"]).netloc.lower() != request.headers.get("Host", "").lower())
                ):
                    response = error_response(request, 403, "跨站写入请求已拒绝", "CROSS_SITE_REQUEST")
                else:
                    response = await call_next(request)
            elif settings.api_key and request.url.path not in {"/health"}:
                if not hmac.compare_digest(request.headers.get("X-API-Key", "").encode("utf-8"), settings.api_key.get_secret_value().encode("utf-8")):
                    response = error_response(request, 401, "缺少有效访问凭据", "UNAUTHORIZED")
                else:
                    response = await call_next(request)
            else:
                response = await call_next(request)
        except OperationalError:
            logger.warning("database_unavailable", extra={"request_id": request_id, "error_type": "OperationalError"})
            response = error_response(request, 503, "数据库暂不可用，请稍后重试", "DATABASE_UNAVAILABLE")
        except Exception as exc:
            logger.error("unexpected_error", extra={"request_id": request_id, "error_type": type(exc).__name__})
            response = error_response(request, 500, "服务内部错误，请凭请求编号联系开发同学", "INTERNAL_ERROR")
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        logger.info("request_completed", extra={"request_id": request_id, "method": request.method, "path": request.url.path, "status_code": response.status_code, "duration_ms": round((time.perf_counter() - started) * 1000, 2)})
        return response

    @application.get("/health", tags=["健康检查"])
    def health(request: Request):
        return success({"status": "ok", "version": "1.0.0", "time_conversion_ready": True, "rule_engine_ready": True, "rule_version": RULE_VERSION, "deployment_scope": "CLOUD_PUBLIC_REVIEW" if settings.cloud_demo_public else "CLOUD_TEAM_DEMO" if settings.app_env == "cloud_demo" else "LOCAL_SINGLE_USER", "app_release": "1.2.0-rc.7"}, request_id=request.state.request_id)

    @application.get("/ready", tags=["健康检查"])
    def ready(request: Request):
        try:
            with request.app.state.database.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            expected_head = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_current_head()
            if version != expected_head:
                raise RuntimeError("数据库迁移版本不匹配")
        except Exception:
            return error_response(request, 503, "数据库尚未就绪", "DATABASE_NOT_READY")
        return success({"status": "ready", "database": "ok", "migration": version, "time_conversion_ready": True, "rule_engine_ready": True}, request_id=request.state.request_id)

    application.include_router(timing_router)
    application.include_router(memory_router)
    application.include_router(advice_router)
    application.include_router(customers_router)
    application.include_router(experience_router)
    application.include_router(knowledge_router)
    application.include_router(deal_reviews_router)
    application.include_router(inquiries_router)
    application.include_router(legacy_inquiries_router)
    application.include_router(market_router)
    application.include_router(quotes_router)
    # Same-origin local demo; no frontend or credentials served in production.
    dist = ROOT.parent / "dist"
    if settings.app_env in {"local", "cloud_demo"} and settings.serve_frontend and not settings.api_key and (dist / "index.html").is_file() and (dist / "assets").is_dir():
        application.mount("/assets", StaticFiles(directory=dist / "assets"), name="frontend-assets")
        def review_html(path):
            if not settings.cloud_demo_public:
                return FileResponse(path)
            notice = (
                '<div id="tp-public-review-notice" role="note" '
                'style="position:fixed;bottom:10px;left:12px;z-index:10000;'
                'max-width:calc(100vw - 24px);box-sizing:border-box;padding:8px 12px;'
                'background:#eff6ff;color:#153b6b;border:1px solid #b5d1ef;'
                'border-radius:8px;font:12px/1.5 system-ui,sans-serif;'
                'box-shadow:0 3px 12px #17365c22">'
                '公开评审 · 独立临时演示数据 · 请勿录入真实客户或密钥 '
                '<button type="button" aria-label="关闭评审提示" '
                'onclick="this.parentElement.remove()" '
                'style="border:0;background:transparent;color:inherit;cursor:pointer">×</button>'
                '</div>'
            )
            html = path.read_text(encoding="utf-8")
            return HTMLResponse(html.replace("</body>", notice + "</body>", 1))
        def frontend_index():
            return review_html(dist / "index.html")
        for path in ("/", "/customers", "/workspace", "/deal-reviews", "/inquiries", "/inquiries/", "/market", "/market/", "/quotes", "/quotes/"):
            application.add_api_route(path, frontend_index, methods=["GET"], include_in_schema=False)
        icon = dist / "favicon.ico"
        if icon.is_file():
            def frontend_icon():
                return FileResponse(icon, media_type="image/x-icon")
            application.add_api_route("/favicon.ico", frontend_icon, methods=["GET", "HEAD"], include_in_schema=False)
        if (dist / "guide" / "index.html").is_file():
            application.mount("/guide", StaticFiles(directory=dist / "guide", html=True), name="user-guide")
        if (dist / "knowledge" / "index.html").is_file():
            def knowledge_index():
                return review_html(dist / "knowledge" / "index.html")
            for path in ("/knowledge", "/knowledge/"):
                application.add_api_route(path, knowledge_index, methods=["GET"], include_in_schema=False)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID", "X-API-Key"],
        expose_headers=["X-Request-ID"],
    )
    if settings.cloud_demo_public:
        application.add_middleware(PublicBodyLimit)
    return application


app = create_app()
