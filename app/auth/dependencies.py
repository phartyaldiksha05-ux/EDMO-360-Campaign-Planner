"""FastAPI dependencies for authentication, CSRF protection, and RBAC."""

from __future__ import annotations

import hmac

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.security import get_session_by_token
from app.config import get_settings
from app.database import get_db
from app.models.user import User, UserRole, UserSession


def get_optional_session(request: Request, db: Session = Depends(get_db)) -> UserSession | None:
    """Return current session if a valid cookie is present, otherwise None."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    return get_session_by_token(db, raw_token)


def get_current_session(
    session_record: UserSession | None = Depends(get_optional_session),
) -> UserSession:
    """Require a valid authenticated session (HTTP 401 otherwise)."""
    if session_record is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in to continue.",
        )
    return session_record


def get_current_user(session_record: UserSession = Depends(get_current_session)) -> User:
    """Return the authenticated User derived strictly from the server-side session."""
    return session_record.user


def require_csrf(
    request: Request,
    session_record: UserSession = Depends(get_current_session),
) -> UserSession:
    """Verify the per-session CSRF token on state-changing API requests."""
    settings = get_settings()
    provided_token = request.headers.get(settings.csrf_header_name, "")
    if not provided_token or not hmac.compare_digest(provided_token, session_record.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
    return session_record


def require_marketing_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Allow access only to Marketing Users; return HTTP 403 for Admissions Advisors."""
    if current_user.role != UserRole.MARKETING_USER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Only Marketing Users can access the Campaign Planner.",
        )
    return current_user


def require_marketing_user_with_csrf(
    request: Request,
    session_record: UserSession = Depends(get_current_session),
) -> User:
    """Require Marketing User role and valid CSRF token for mutating API calls."""
    user = session_record.user
    if user.role != UserRole.MARKETING_USER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Only Marketing Users can modify Campaign Planner resources.",
        )
    settings = get_settings()
    provided_token = request.headers.get(settings.csrf_header_name, "")
    if not provided_token or not hmac.compare_digest(provided_token, session_record.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
    return user
