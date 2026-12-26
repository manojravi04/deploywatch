from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app import auth, health, history, incidents, monitors, overview, status
from app.config import settings
from app.errors import register_error_handlers

app = FastAPI(
    title="DeployWatch API",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
# SameSite=strict is the CSRF protection: other sites' requests arrive without the cookie.
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    max_age=7 * 24 * 60 * 60,
    same_site="strict",
    https_only=settings.cookie_secure,
)
register_error_handlers(app)
app.include_router(health.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(monitors.router, prefix="/api/v1")
app.include_router(history.router, prefix="/api/v1")
app.include_router(incidents.router, prefix="/api/v1")
app.include_router(overview.router, prefix="/api/v1")
app.include_router(status.router, prefix="/api/v1")
