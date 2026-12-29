from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import router
from app.core.config import Settings
from app.core.errors import ApiError, api_error_handler, unhandled_handler, validation_handler
from app.core.logging_config import setup_logging
from app.core.rate_limit import RateLimiter
from app.database.mongo import connect, create_indexes

logger = setup_logging()

async def security_headers(request, call_next):
    """Plain hardening headers on every API response.

    This is the backend API only, so a strict content policy is safe
    here and cannot break the Next.js frontend on its own origin.
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    # Strict policy on API data only; the /docs page needs its own assets.
    if request.url.path.startswith(("/api/", "/health")):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response

def create_app(db=None, settings=None):
    settings = settings or Settings.from_env()
    settings.validate()

    @asynccontextmanager
    async def lifespan(app):
        try:
            create_indexes(app.state.db)
        except Exception:
            logger.warning("index creation failed; database may be unavailable")
        yield

    app = FastAPI(title="AI Business Intelligence & Data Analytics Platform API", version="1.0.0",
                  description="AI Business Intelligence & Data Analytics Platform. Auth, organizations, data uploads, deterministic KPI analytics, the AI analyst, reports, forecasting, and anomaly detection.",
                  lifespan=lifespan)
    app.state.settings = settings
    app.state.db = db if db is not None else connect(settings)
    app.state.rate_limiter = RateLimiter(settings.auth_rate_limit_per_minute)
    app.state.analyst_rate_limiter = RateLimiter(
        settings.analyst_rate_limit_per_minute)
    app.middleware("http")(security_headers)
    # Only the methods and headers the frontend actually sends,
    # and only from the origins named in CORS_ORIGINS.
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Organization-Id"],
        expose_headers=["Content-Disposition"])
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_handler)
    app.add_exception_handler(Exception, unhandled_handler)
    app.include_router(router)
    return app

app = create_app()
