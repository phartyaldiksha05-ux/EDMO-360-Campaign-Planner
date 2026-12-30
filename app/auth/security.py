"""Password hashing (scrypt) and opaque database-backed session helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models.common import utc_now
from app.models.user import User, UserSession

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 64
SALT_BYTES = 16


def hash_password(password: str) -> str:
    """Hash a plaintext password using Python's built-in scrypt with a random salt."""
    if not password:
        raise ValueError("Password must not be empty.")
    salt = secrets.token_bytes(SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
    except ValueError:
        return False

    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


def generate_session_token() -> str:
    """Generate a cryptographically secure opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    """Store only the SHA-256 hash of session tokens in the database."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a per-session CSRF token."""
    return secrets.token_urlsafe(32)


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """Look up an active user by email and verify password."""
    normalized = email.strip().lower()
    user = db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def create_user_session(db: Session, user: User) -> tuple[str, UserSession]:
    """Create a persistent DB session and return (raw_cookie_token, session_record)."""
    settings = get_settings()
    raw_token = generate_session_token()
    token_digest = hash_session_token(raw_token)
    csrf_token = generate_csrf_token()
    expires_at = utc_now() + timedelta(hours=settings.session_ttl_hours)

    # Opportunistically clean up expired sessions for this user
    db.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.expires_at < utc_now(),
        )
    )

    session_record = UserSession(
        user_id=user.id,
        token_hash=token_digest,
        csrf_token=csrf_token,
        expires_at=expires_at,
    )
    db.add(session_record)
    db.commit()
    db.refresh(session_record)
    return raw_token, session_record


def get_session_by_token(db: Session, raw_token: str | None) -> UserSession | None:
    """Return an active, unexpired UserSession with eagerly loaded user, or None."""
    if not raw_token:
        return None
    token_digest = hash_session_token(raw_token)
    stmt = (
        select(UserSession)
        .options(joinedload(UserSession.user))
        .where(UserSession.token_hash == token_digest)
    )
    session_record = db.execute(stmt).scalar_one_or_none()
    if session_record is None:
        return None

    if session_record.expires_at < utc_now() or not session_record.user.is_active:
        db.delete(session_record)
        db.commit()
        return None

    return session_record


def delete_user_session(db: Session, raw_token: str | None) -> None:
    """Invalidate a session on logout."""
    if not raw_token:
        return
    token_digest = hash_session_token(raw_token)
    db.execute(delete(UserSession).where(UserSession.token_hash == token_digest))
    db.commit()
