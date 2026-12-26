from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app import health

app = FastAPI(
    title="DeployWatch API",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
app.include_router(health.router, prefix="/api/v1")


@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    """Give every HTTP error, including unknown routes, the same envelope."""
    if isinstance(exc.detail, dict):
        error = exc.detail
    else:
        error = {"code": HTTPStatus(exc.status_code).name.lower(), "message": exc.detail}
    return JSONResponse({"error": error}, exc.status_code, exc.headers)
