"""Public error contracts. Exception details are intentionally kept out of responses."""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.utils import is_body_allowed_for_status_code
from pydantic import BaseModel
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response


class ErrorResponse(BaseModel):
    code: str
    message: str
    request_id: str


class ApplicationError(Exception):
    status = 500
    code = "application_error"
    public_message = "The application could not complete the request."
    headers = None


def error_response(
    request: Request, status: int, code: str, message: str, headers=None,
) -> JSONResponse:
    payload = ErrorResponse(code=code, message=message, request_id=request.state.request_id)
    return JSONResponse(payload.model_dump(), status, headers=headers)


async def application_error(request: Request, exc: ApplicationError) -> JSONResponse:
    return error_response(request, exc.status, exc.code, exc.public_message, exc.headers)


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(request, 422, "validation_error", "Request validation failed.")


async def http_error(request: Request, exc: HTTPException) -> Response:
    if not is_body_allowed_for_status_code(exc.status_code):
        return Response(status_code=exc.status_code, headers=exc.headers)
    try:
        message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        message = "HTTP request failed."
    return error_response(request, exc.status_code, f"http_{exc.status_code}", message, exc.headers)


async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    return error_response(request, 500, "internal_error", "An unexpected error occurred.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApplicationError, application_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(Exception, unexpected_error)
