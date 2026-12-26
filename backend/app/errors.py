"""One JSON shape for every error: {"error": {"code", "message", "fields"?}}."""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class FieldError(BaseModel):
    field: str
    message: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: list[FieldError] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


def _http_error(request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict):
        error = exc.detail
    else:
        error = {"code": HTTPStatus(exc.status_code).name.lower(), "message": exc.detail}
    return JSONResponse({"error": error}, exc.status_code, exc.headers)


def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Pydantic's errors include the submitted input. Leave it out: it may hold a password.
    fields = []
    for error in exc.errors():
        location = [str(part) for part in error["loc"]]
        if location and location[0] in ("body", "path", "query"):
            location = location[1:]
        fields.append({"field": ".".join(location), "message": error["msg"]})
    return JSONResponse(
        {
            "error": {
                "code": "validation_error",
                "message": "Some values are not valid.",
                "fields": fields,
            }
        },
        422,
    )


def _database_error(request: Request, exc: OperationalError) -> JSONResponse:
    logger.warning("Database unavailable", exc_info=exc)
    return JSONResponse(
        {"error": {"code": "database_unavailable", "message": "The database is not reachable."}},
        503,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.exception_handler(HTTPException)(_http_error)
    app.exception_handler(RequestValidationError)(_validation_error)
    app.exception_handler(OperationalError)(_database_error)
