"""Authentication API endpoints: login, logout, and current session profile."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.security import authenticate_user, create_user_session, delete_user_session
from app.config import get_settings
from app.database import get_db
from app.models.user import User, UserRole, UserSession
from app.schemas.auth import LoginRequest, LoginResponse, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> LoginResponse:
    """Authenticate user credentials and issue an HttpOnly database-backed session cookie."""
    user = authenticate_user(db, payload.email, payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    settings = get_settings()
    raw_token, session_record = create_user_session(db, user)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )

    redirect_url = "/dashboard" if user.role == UserRole.MARKETING_USER else "/forbidden"
    return LoginResponse(
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role.value,
            is_active=user.is_active,
            created_at=user.created_at,
        ),
        csrf_token=session_record.csrf_token,
        redirect_url=redirect_url,
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    _session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete server-side session record and clear the session cookie."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    delete_user_session(db, raw_token)
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role.value,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
    )
