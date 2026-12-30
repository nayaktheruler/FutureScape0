from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.api.v1 import auth, data_models, governance, orgs, projects, simulations, startup, stocks, viability
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.errors import build_error_response
from app.core.metrics import metrics
from app.core.storage import storage
import app.models  # noqa: F401
from app.services.connectivity import test_redis_connection
from app.services.seed import seed_demo_tenant

logger = logging.getLogger("futurescape.api")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.is_production:
        if len(settings.JWT_SECRET_KEY or "") < 32 or "CHANGE_ME" in settings.JWT_SECRET_KEY:
            logger.error(json.dumps({"event": "security_warning", "detail": "Weak or default JWT_SECRET_KEY in production!"}))
        if "*" in settings.cors_origin_list:
            logger.error(json.dumps({"event": "security_warning", "detail": "Wildcard CORS origin configured in production!"}))
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_tenant(db)
    finally:
        db.close()
    yield
    # Graceful shutdown: dispose DB connection pool cleanly
    engine.dispose()
    logger.info(json.dumps({"event": "shutdown", "status": "clean"}))


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Futurescape API",
        description="AI-assisted, explainable business decision simulation engine.",
        version=settings.API_VERSION,
        lifespan=lifespan,
    )

    cors_kwargs = {
        "allow_origins": settings.cors_origin_list,
        "allow_credentials": True,
        "allow_methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        "allow_headers": ["Authorization", "Content-Type", "X-Organization-Id", "Idempotency-Key", "X-Correlation-Id"],
    }
    if settings.CORS_ORIGIN_REGEX.strip():
        cors_kwargs["allow_origin_regex"] = settings.CORS_ORIGIN_REGEX.strip()
    app.add_middleware(CORSMiddleware, **cors_kwargs)

    @app.middleware("http")
    async def security_headers_and_correlation(request: Request, call_next):
        corr_id = request.headers.get("X-Correlation-Id") or str(uuid.uuid4())
        request.state.correlation_id = corr_id
        t0 = time.monotonic()
        response = await call_next(request)
        duration_ms = round((time.monotonic() - t0) * 1000, 1)
        response.headers["X-Correlation-Id"] = corr_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # Record runtime telemetry & structured request log (never logs Authorization, cookies, bodies, or API keys)
        if request.url.path not in ("/health", "/api/health"):
            metrics.record(request.method, request.url.path, response.status_code, duration_ms, corr_id)
            logger.info(
                json.dumps(
                    {
                        "event": "http_request",
                        "method": request.method,
                        "path": request.url.path,
                        "status": response.status_code,
                        "duration_ms": duration_ms,
                        "correlation_id": corr_id,
                    }
                )
            )
        return response

    @app.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException):
        if isinstance(exc.detail, dict):
            return build_error_response(
                request,
                exc.status_code,
                exc.detail.get("code", "HTTP_ERROR"),
                exc.detail.get("message", "Request failed."),
                exc.detail.get("details"),
            )
        return build_error_response(request, exc.status_code, "HTTP_ERROR", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        return build_error_response(request, 422, "VALIDATION_ERROR", "Request validation failed.", exc.errors())

    @app.exception_handler(OperationalError)
    async def db_operational_exc_handler(request: Request, _exc: OperationalError):
        return build_error_response(
            request,
            503,
            "DATABASE_UNAVAILABLE",
            "Database connection failed. Please retry shortly.",
        )

    @app.exception_handler(SQLAlchemyError)
    async def db_generic_exc_handler(request: Request, _exc: SQLAlchemyError):
        return build_error_response(
            request,
            500,
            "DATABASE_ERROR",
            "A database error occurred while processing the request.",
        )

    def _build_health_payload():
        db_status = "Connected"
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            db_status = "Failed"
        redis_info = test_redis_connection()
        s3_info = storage.check_s3_health()
        overall = "ok" if db_status == "Connected" else "degraded"
        return {
            "status": overall,
            "available": db_status == "Connected",
            "service": "futurescape-api",
            "backend_status": "Connected",
            "database_status": db_status,
            "database_dialect": engine.dialect.name,
            "redis_status": redis_info["status"],
            "s3_status": s3_info["status"],
            "version": settings.API_VERSION,
            "engine_version": settings.ENGINE_VERSION,
        }

    @app.get("/health", tags=["health"])
    def health():
        return _build_health_payload()

    @app.get("/api/health", tags=["health"])
    def api_health():
        return _build_health_payload()

    prefix = "/v1"
    app.include_router(auth.router, prefix=prefix)
    app.include_router(orgs.router, prefix=prefix)
    app.include_router(projects.router, prefix=prefix)
    app.include_router(data_models.router, prefix=prefix)
    app.include_router(simulations.router, prefix=prefix)
    app.include_router(governance.router, prefix=prefix)
    app.include_router(startup.router, prefix=prefix)
    app.include_router(viability.router, prefix=prefix)
    app.include_router(stocks.router, prefix=prefix)

    return app


app = create_app()
