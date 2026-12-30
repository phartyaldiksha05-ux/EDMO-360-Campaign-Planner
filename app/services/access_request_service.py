"""Business logic for public access requests and Marketing User approval workflow."""

from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.models.access_request import AccessRequest, AccessRequestStatus
from app.models.common import utc_now
from app.models.user import User, UserRole
from app.services.audit_service import record_audit_log


class AccessRequestError(Exception):
    """Raised when an access request workflow rule is violated."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def submit_access_request(
    db: Session,
    *,
    full_name: str,
    email: str,
    reason: str,
) -> AccessRequest:
    """Create a pending access request with duplicate and existing-account checks."""
    normalized_email = email.strip().lower()

    existing_user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if existing_user is not None:
        raise AccessRequestError(
            "An account with this email address already exists. Please sign in instead.",
            status_code=409,
        )

    existing_pending = db.execute(
        select(AccessRequest).where(
            AccessRequest.email == normalized_email,
            AccessRequest.status == AccessRequestStatus.PENDING,
        )
    ).scalar_one_or_none()
    if existing_pending is not None:
        raise AccessRequestError(
            "A pending access request already exists for this email address. Please wait for review.",
            status_code=409,
        )

    try:
        req = AccessRequest(
            full_name=full_name.strip(),
            email=normalized_email,
            reason=reason.strip(),
            status=AccessRequestStatus.PENDING,
        )
        db.add(req)
        db.flush()

        record_audit_log(
            db,
            user=None,
            actor_email=normalized_email,
            action="SUBMIT_ACCESS_REQUEST",
            entity_type="access_request",
            entity_id=req.id,
            summary=f"Access request submitted by {req.full_name} ({req.email}).",
            details={"requester_name": req.full_name, "status": req.status.value},
        )
        db.commit()
        db.refresh(req)
        return req
    except Exception:
        db.rollback()
        raise


def list_access_requests(db: Session, status_filter: str | None = None) -> list[AccessRequest]:
    """Return access requests ordered newest first, optionally filtered by status."""
    stmt = select(AccessRequest)
    if status_filter and status_filter != "all":
        try:
            enum_val = AccessRequestStatus(status_filter)
        except ValueError as exc:
            raise AccessRequestError("Invalid status filter.", status_code=400) from exc
        stmt = stmt.where(AccessRequest.status == enum_val)
    stmt = stmt.order_by(AccessRequest.created_at.desc(), AccessRequest.id.desc())
    return list(db.execute(stmt).scalars().all())


def _get_pending_request_or_error(db: Session, request_id: int) -> AccessRequest:
    req = db.get(AccessRequest, request_id)
    if req is None:
        raise AccessRequestError("Access request not found.", status_code=404)
    if req.status != AccessRequestStatus.PENDING:
        raise AccessRequestError(
            f"This access request has already been {req.status.value} and cannot be processed again.",
            status_code=409,
        )
    return req


def approve_access_request(
    db: Session,
    *,
    request_id: int,
    role_value: str,
    review_note: str | None,
    reviewer: User,
) -> tuple[AccessRequest, User, str]:
    """Atomically approve a pending request, create the active User account, and log audit."""
    req = _get_pending_request_or_error(db, request_id)

    try:
        assigned_role = UserRole(role_value)
    except ValueError as exc:
        raise AccessRequestError("Invalid role specified for approval.", status_code=422) from exc

    existing_user = db.execute(select(User).where(User.email == req.email)).scalar_one_or_none()
    if existing_user is not None:
        raise AccessRequestError(
            "An account with this email address already exists.",
            status_code=409,
        )

    # Generate a strong random one-time password; only the salted scrypt hash is stored.
    temp_password = f"CU-{secrets.token_urlsafe(12)}"

    try:
        new_user = User(
            email=req.email,
            full_name=req.full_name,
            role=assigned_role,
            password_hash=hash_password(temp_password),
            is_active=True,
        )
        db.add(new_user)
        db.flush()

        req.status = AccessRequestStatus.APPROVED
        req.assigned_role = assigned_role
        req.review_note = review_note
        req.reviewed_by_id = reviewer.id
        req.reviewed_at = utc_now()
        req.created_user_id = new_user.id

        record_audit_log(
            db,
            user=reviewer,
            action="APPROVE_ACCESS_REQUEST",
            entity_type="access_request",
            entity_id=req.id,
            summary=(
                f"Approved access request for {req.email} with role '{assigned_role.value}' "
                f"(user #{new_user.id})."
            ),
            details={
                "requester_email": req.email,
                "assigned_role": assigned_role.value,
                "created_user_id": new_user.id,
                "review_note": review_note,
            },
        )
        db.commit()
        db.refresh(req)
        db.refresh(new_user)
        return req, new_user, temp_password
    except Exception:
        db.rollback()
        raise


def reject_access_request(
    db: Session,
    *,
    request_id: int,
    review_note: str | None,
    reviewer: User,
) -> AccessRequest:
    """Atomically reject a pending request and write an audit log entry."""
    req = _get_pending_request_or_error(db, request_id)

    try:
        req.status = AccessRequestStatus.REJECTED
        req.review_note = review_note
        req.reviewed_by_id = reviewer.id
        req.reviewed_at = utc_now()

        record_audit_log(
            db,
            user=reviewer,
            action="REJECT_ACCESS_REQUEST",
            entity_type="access_request",
            entity_id=req.id,
            summary=f"Rejected access request for {req.email}.",
            details={
                "requester_email": req.email,
                "review_note": review_note,
            },
        )
        db.commit()
        db.refresh(req)
        return req
    except Exception:
        db.rollback()
        raise
