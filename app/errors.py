from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

DEFAULT_ERROR_CODES: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "bad_request",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_422_UNPROCESSABLE_ENTITY: "validation_error",
}


def _default_code_for_status(status_code: int) -> str:
    return DEFAULT_ERROR_CODES.get(status_code, "request_error")


def make_error_payload(code: str, message: str, details: Any | None = None) -> dict[str, Any]:
    error = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error}


def make_http_error(status_code: int, message: str, code: str | None = None) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "code": code or _default_code_for_status(status_code),
            "message": message,
        },
    )


def _normalize_http_exception_detail(status_code: int, detail: Any) -> dict[str, Any]:
    if isinstance(detail, dict):
        code = str(detail.get("code") or _default_code_for_status(status_code))
        message = str(detail.get("message") or detail.get("detail") or "Request failed")
        details = detail.get("details")
        return make_error_payload(code=code, message=message, details=details)

    return make_error_payload(
        code=_default_code_for_status(status_code),
        message=str(detail),
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    payload = _normalize_http_exception_detail(exc.status_code, exc.detail)
    return JSONResponse(status_code=exc.status_code, content=payload)


async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details = [
        {
            "location": [str(part) for part in error["loc"]],
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    payload = make_error_payload(
        code="validation_error",
        message="Request validation failed",
        details=details,
    )
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=payload)
