from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import ApplicationError
from app.core.security import InvalidCredentials, Security
from app.database.session import DBSession, DatabaseUnavailable
from app.models.identity import User
from app.schemas.identity import AccessToken, Login, Registration, UserView
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "floodvision_refresh"
bearer = HTTPBearer(auto_error=False)


class OriginRejected(ApplicationError):
    status = 403
    code = "origin_rejected"
    public_message = "The request origin is not authorized."


def get_security(request: Request) -> Security:
    security = request.app.state.security
    if security is None:
        raise DatabaseUnavailable()
    return security


AuthSecurity = Annotated[Security, Depends(get_security)]


def current_user(
    db: DBSession, security: AuthSecurity,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise InvalidCredentials()
    user_id, family_id = security.verify_access(credentials.credentials)
    return auth.authenticated_user(db, user_id, family_id)


CurrentUser = Annotated[User, Depends(current_user)]


def trusted_origin(request: Request, security: AuthSecurity) -> None:
    if request.headers.getlist("Origin") != [security.settings.auth_origin]:
        raise OriginRejected()


def _cookie_settings(request: Request, security: Security) -> dict:
    return {
        "path": request.app.state.settings.api_prefix + "/auth",
        "secure": security.settings.auth_cookie_secure,
        "httponly": True,
        "samesite": security.settings.auth_cookie_samesite,
    }


def _token_response(
    request: Request, response: Response, security: Security, access: str, refresh: str, max_age: int,
) -> AccessToken:
    response.set_cookie(COOKIE, refresh, max_age=max_age, **_cookie_settings(request, security))
    response.headers["Cache-Control"] = "no-store"
    return AccessToken(access_token=access, expires_in=security.settings.auth_access_seconds)


@router.post("/register", status_code=201)
def register(payload: Registration, request: Request, db: DBSession, security: AuthSecurity) -> UserView:
    return UserView.model_validate(auth.register(db, security, payload, request.state.request_id))


@router.post("/token", dependencies=[Depends(trusted_origin)])
def token(
    payload: Login, request: Request, response: Response, db: DBSession, security: AuthSecurity,
) -> AccessToken:
    access, refresh = auth.login(db, security, payload, request.state.request_id)
    return _token_response(request, response, security, access, refresh, security.settings.auth_refresh_seconds)


@router.post("/refresh", dependencies=[Depends(trusted_origin)])
def refresh(request: Request, response: Response, db: DBSession, security: AuthSecurity) -> AccessToken:
    access, refresh_token, max_age = auth.rotate(
        db, security, request.cookies.get(COOKIE), request.state.request_id,
    )
    return _token_response(request, response, security, access, refresh_token, max_age)


@router.post("/logout", status_code=204, dependencies=[Depends(trusted_origin)])
def logout(request: Request, db: DBSession, security: AuthSecurity) -> Response:
    auth.logout(db, request.cookies.get(COOKIE), request.state.request_id)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(COOKIE, **_cookie_settings(request, security))
    return response


@router.get("/me")
def me(user: CurrentUser) -> UserView:
    return UserView.model_validate(user)
