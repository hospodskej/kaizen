"""User and login-session services. Raw session tokens never touch the database."""

import hashlib
import hmac
import secrets
from datetime import timedelta

from sqlmodel import Session, col, delete, select

from app.core import clock
from app.core.errors import DomainError
from app.security.models import AuthSession, User
from app.security.passwords import hash_password, needs_rehash, verify_password

TOUCH_INTERVAL = timedelta(minutes=5)

# Server-side pepper for session-token hashes (KAIZEN_SECRET_KEY). A leaked database alone
# cannot be matched against cookies, and rotating the key signs every device out.
_pepper: bytes = b""


def configure(secret_key: str) -> None:
    global _pepper
    _pepper = secret_key.encode()


def _token_hash(token: str) -> str:
    if not _pepper:
        raise RuntimeError("security.service.configure() was not called")
    return hmac.new(_pepper, token.encode(), hashlib.sha256).hexdigest()


def get_user_by_username(session: Session, username: str) -> User | None:
    return session.exec(select(User).where(User.username == username.strip().lower())).first()


def count_users(session: Session) -> int:
    return len(session.exec(select(User.id)).all())


def create_user(session: Session, username: str, password: str) -> User:
    username = username.strip().lower()
    if not username or len(username) > 64:
        raise DomainError("username must be 1-64 characters")
    if get_user_by_username(session, username):
        raise DomainError(f"user {username!r} already exists")
    user = User(username=username, password_hash=hash_password(password))
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def set_password(session: Session, username: str, password: str) -> None:
    user = get_user_by_username(session, username)
    if user is None:
        raise DomainError(f"user {username!r} not found")
    user.password_hash = hash_password(password)
    session.add(user)
    # Changing the password signs out every device.
    session.exec(delete(AuthSession).where(col(AuthSession.user_id) == user.id))
    session.commit()


def authenticate(session: Session, username: str, password: str) -> User | None:
    user = get_user_by_username(session, username)
    if not verify_password(user.password_hash if user else None, password):
        return None
    assert user is not None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        session.add(user)
        session.commit()
    return user


def create_session(
    session: Session,
    user: User,
    *,
    user_agent: str = "",
    idle_days: int,
    absolute_days: int,
    label: str = "",
) -> tuple[str, AuthSession]:
    """Create a login session. Returns (raw cookie token, row)."""
    now = clock.now_utc()
    token = secrets.token_urlsafe(32)
    row = AuthSession(
        token_hash=_token_hash(token),
        user_id=user.id,  # type: ignore[arg-type]
        csrf_token=secrets.token_urlsafe(32),
        user_agent=user_agent[:255],
        label=label[:64],
        created_at=now,
        last_seen_at=now,
        expires_at=min(now + timedelta(days=idle_days), now + timedelta(days=absolute_days)),
    )
    session.add(row)
    _purge_expired(session)
    session.commit()
    session.refresh(row)
    return token, row


def resolve_session(
    session: Session, token: str | None, *, idle_days: int, absolute_days: int
) -> AuthSession | None:
    """Look up a live session by raw token, sliding its idle expiry."""
    if not token or len(token) > 128:
        return None
    row = session.exec(
        select(AuthSession).where(AuthSession.token_hash == _token_hash(token))
    ).first()
    now = clock.now_utc()
    if row is None:
        return None
    if row.expires_at <= now:
        session.delete(row)
        session.commit()
        return None
    if now - row.last_seen_at >= TOUCH_INTERVAL:
        row.last_seen_at = now
        row.expires_at = min(
            now + timedelta(days=idle_days), row.created_at + timedelta(days=absolute_days)
        )
        session.add(row)
        session.commit()
    return row


def revoke_session(session: Session, token: str | None) -> None:
    if token:
        session.exec(delete(AuthSession).where(col(AuthSession.token_hash) == _token_hash(token)))
        session.commit()


def list_sessions(session: Session, user_id: int) -> list[AuthSession]:
    return list(
        session.exec(
            select(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.expires_at > clock.now_utc())
            .order_by(col(AuthSession.last_seen_at).desc())
        ).all()
    )


def revoke_session_by_id(session: Session, user_id: int, session_id: int) -> None:
    session.exec(
        delete(AuthSession).where(
            col(AuthSession.id) == session_id, col(AuthSession.user_id) == user_id
        )
    )
    session.commit()


def _purge_expired(session: Session) -> None:
    session.exec(delete(AuthSession).where(col(AuthSession.expires_at) <= clock.now_utc()))
