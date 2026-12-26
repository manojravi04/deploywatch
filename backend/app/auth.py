from secrets import compare_digest

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app import login_limit
from app.config import settings
from app.errors import ErrorResponse

router = APIRouter(
    prefix="/session",
    tags=["session"],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


class Login(BaseModel):
    password: str


def require_admin(request: Request) -> None:
    if not request.session.get("admin"):
        raise HTTPException(401, {"code": "not_authenticated", "message": "Please log in."})


@router.post("", status_code=204, responses={429: {"model": ErrorResponse}})
def log_in(body: Login, request: Request) -> None:
    client = request.client.host if request.client else ""
    if wait := login_limit.seconds_until_allowed(client):
        raise HTTPException(
            429,
            {"code": "too_many_attempts", "message": f"Too many attempts. Wait {wait} seconds."},
            {"Retry-After": str(wait)},
        )
    if not compare_digest(body.password.encode(), settings.admin_password.encode()):
        raise HTTPException(401, {"code": "wrong_password", "message": "Wrong password."})
    login_limit.forget(client)
    request.session["admin"] = True


@router.get("", status_code=204, dependencies=[Depends(require_admin)])
def check_session() -> None:
    """204 when logged in, 401 when not."""


@router.delete("", status_code=204)
def log_out(request: Request) -> None:
    request.session.clear()
