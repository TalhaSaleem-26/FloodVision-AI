from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.core.security import InvalidCredentials, Security
from app.models.identity import RefreshSession, User
from app.schemas.identity import Login, Registration
from app.services.audit import record_event


class DuplicateAccount(ApplicationError):
    status = 409
    code = "duplicate_account"
    public_message = "An account with that email already exists."


def password_text(payload: Login) -> str:
    return payload.password.get_secret_value()


def register(db: Session, security: Security, payload: Registration, request_id: str) -> User:
    user = User(
        email=payload.email, display_name=payload.display_name,
        password_hash=security.passwords.hash(password_text(payload)),
    )
    try:
        db.add(user)
        db.flush()
        record_event(db, request_id, user.id, "auth.register", "user", user.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == "uq_users_email":
            raise DuplicateAccount() from None
        raise
    return user


def _new_session(
    db: Session, user_id: UUID, family_id: UUID, expires_at: datetime,
) -> tuple[RefreshSession, str]:
    raw = token_urlsafe(32)
    session = RefreshSession(
        user_id=user_id, family_id=family_id, digest=sha256(raw.encode()).hexdigest(),
        expires_at=expires_at,
    )
    db.add(session)
    return session, raw


def login(db: Session, security: Security, payload: Login, request_id: str) -> tuple[str, str]:
    user = db.scalar(select(User).where(User.email == payload.email).with_for_update())
    stored = user.password_hash if user else security.dummy_hash
    if not security.verify_password(stored, password_text(payload)) or not user or user.status != "active":
        raise InvalidCredentials()
    if security.passwords.check_needs_rehash(stored):
        user.password_hash = security.passwords.hash(password_text(payload))
    now = datetime.now(UTC)
    user.last_login_at = now
    family = uuid4()
    _, raw = _new_session(db, user.id, family, now + timedelta(seconds=security.settings.auth_refresh_seconds))
    record_event(db, request_id, user.id, "auth.login", "token_family", family)
    db.commit()
    return security.issue_access(user.id, family), raw


def _locked_session(db: Session, raw: str | None) -> tuple[User, RefreshSession]:
    if not raw or len(raw) != 43 or not raw.isascii():
        raise InvalidCredentials()
    digest = sha256(raw.encode()).hexdigest()
    user_id = db.scalar(select(RefreshSession.user_id).where(RefreshSession.digest == digest))
    if user_id is None:
        raise InvalidCredentials()
    # Serialize login, rotation and revocation for this user. Read the token after locking.
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    session = db.scalar(select(RefreshSession).where(RefreshSession.digest == digest))
    if user is None or session is None:
        raise InvalidCredentials()
    return user, session


def _revoke_family(db: Session, session: RefreshSession, now: datetime) -> None:
    db.execute(update(RefreshSession).where(
        RefreshSession.user_id == session.user_id, RefreshSession.family_id == session.family_id,
        RefreshSession.revoked_at.is_(None),
    ).values(revoked_at=now))


def rotate(db: Session, security: Security, raw: str | None, request_id: str) -> tuple[str, str, int]:
    user, session = _locked_session(db, raw)
    now = datetime.now(UTC)
    if session.replaced_by_id is not None:
        _revoke_family(db, session, now)
        record_event(db, request_id, user.id, "auth.refresh_reuse", "token_family", session.family_id)
        db.commit()
        raise InvalidCredentials()
    if session.revoked_at is not None or session.expires_at <= now or user.status != "active":
        raise InvalidCredentials()
    session.revoked_at = now
    db.flush()
    replacement, raw_replacement = _new_session(db, user.id, session.family_id, session.expires_at)
    db.flush()
    session.replaced_by_id = replacement.id
    record_event(db, request_id, user.id, "auth.refresh", "token_family", session.family_id)
    db.commit()
    max_age = max(1, int((replacement.expires_at - now).total_seconds()))
    return security.issue_access(user.id, session.family_id), raw_replacement, max_age


def logout(db: Session, raw: str | None, request_id: str) -> None:
    try:
        user, session = _locked_session(db, raw)
    except InvalidCredentials:
        return
    _revoke_family(db, session, datetime.now(UTC))
    record_event(db, request_id, user.id, "auth.logout", "token_family", session.family_id)
    db.commit()


def authenticated_user(db: Session, user_id: UUID, family_id: UUID) -> User:
    user = db.scalar(select(User).join(RefreshSession).where(
        User.id == user_id, User.status == "active",
        RefreshSession.family_id == family_id,
        RefreshSession.revoked_at.is_(None), RefreshSession.expires_at > datetime.now(UTC),
    ))
    if user is None:
        raise InvalidCredentials()
    return user
