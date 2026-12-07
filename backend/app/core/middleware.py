import logging
import re
from contextvars import ContextVar
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response, unexpected_error

REQUEST_ID_HEADER = "X-Request-ID"
request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)
_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp, logger: logging.Logger, service: str) -> None:
        self.app = app
        self.logger = logger
        self.service = service

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        identifiers = Headers(scope=scope).getlist(REQUEST_ID_HEADER)
        request_id = (
            identifiers[0]
            if len(identifiers) == 1 and _REQUEST_ID.fullmatch(identifiers[0])
            else uuid4().hex
        )
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_context.set(request_id)
        started = perf_counter()
        status = 500

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            request_id_context.reset(token)
            method = scope["method"]
            self.logger.log(
                logging.ERROR if status >= 500 else logging.INFO,
                "request_completed",
                extra={
                    "service": self.service,
                    "request_id": request_id,
                    "method": method if method in _METHODS else "OTHER",
                    "route": getattr(scope.get("route"), "path", "<unmatched>"),
                    "status": status,
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                },
            )


class PublicCORSMiddleware(CORSMiddleware):
    def preflight_response(self, request_headers: Headers):
        response = super().preflight_response(request_headers)
        if response.status_code == 200:
            return response
        headers = {
            name: value for name, value in response.headers.items()
            if name not in {"content-length", "content-type"}
        }
        return JSONResponse(
            {
                "code": "cors_preflight_rejected",
                "message": "CORS preflight rejected.",
                "request_id": request_id_context.get(),
            },
            status_code=response.status_code,
            headers=headers,
        )


class InternalErrorBoundary:
    """Handle pre-response failures inside CORS and request correlation."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def track_start(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, track_start)
        except Exception as exc:
            if response_started:
                raise
            response = await unexpected_error(Request(scope), exc)
            await response(scope, receive, send)


class IdentityBodyLimit:
    """Bound buffered JSON on the current identity and workspace mutation routes."""

    def __init__(self, app: ASGIApp, prefix: str) -> None:
        self.app = app
        self.prefixes = tuple(prefix + part for part in ("/auth/", "/workspaces", "/uploads/", "/analyses"))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http" or scope["method"] not in {"POST", "PATCH"}
            or not scope["path"].startswith(self.prefixes)
        ):
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > 8192:
                response = error_response(Request(scope), 413, "body_too_large", "Request body exceeds 8 KiB.")
                await response(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        buffered = {"type": "http.request", "body": bytes(body), "more_body": False}
        consumed = False

        async def replay() -> Message:
            nonlocal consumed
            if consumed:
                return await receive()
            consumed = True
            return buffered

        await self.app(scope, replay, send)
