"""API endpoints for public access request submission and Marketing User review."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_marketing_user, require_marketing_user_with_csrf
from app.database import get_db
from app.models.access_request import AccessRequest
from app.models.user import User
from app.schemas.access_request import (
    AccessRequestApprove,
    AccessRequestCreate,
    AccessRequestDecisionResponse,
    AccessRequestReject,
    AccessRequestResponse,
    AccessRequestSubmitResponse,
)
from app.services.access_request_service import (
    AccessRequestError,
    approve_access_request,
    list_access_requests,
    reject_access_request,
    submit_access_request,
)

router = APIRouter(prefix="/api/access-requests", tags=["access-requests"])


def _serialize_request(db: Session, req: AccessRequest) -> AccessRequestResponse:
    reviewer_email: str | None = None
    if req.reviewed_by_id is not None:
        reviewer = db.get(User, req.reviewed_by_id)
        reviewer_email = reviewer.email if reviewer else None

    return AccessRequestResponse(
        id=req.id,
        full_name=req.full_name,
        email=req.email,
        reason=req.reason,
        status=req.status.value,
        assigned_role=req.assigned_role.value if req.assigned_role else None,
        review_note=req.review_note,
        reviewed_by_email=reviewer_email,
        reviewed_at=req.reviewed_at,
        created_user_id=req.created_user_id,
        created_at=req.created_at,
    )


@router.post("", response_model=AccessRequestSubmitResponse, status_code=status.HTTP_201_CREATED)
def create_access_request(
    payload: AccessRequestCreate,
    db: Session = Depends(get_db),
) -> AccessRequestSubmitResponse:
    """Public endpoint: submit an access request. Does NOT issue a session or allow role selection."""
    try:
        req = submit_access_request(
            db,
            full_name=payload.full_name,
            email=payload.email,
            reason=payload.reason,
        )
    except AccessRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return AccessRequestSubmitResponse(
        id=req.id,
        status=req.status.value,
        message=(
            "Your access request has been submitted and is pending review by a Connected University Marketing administrator."
        ),
    )


@router.get("", response_model=list[AccessRequestResponse])
def get_access_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> list[AccessRequestResponse]:
    """Protected endpoint: only Marketing Users can view access requests."""
    try:
        rows = list_access_requests(db, status_filter=status_filter)
    except AccessRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return [_serialize_request(db, row) for row in rows]


@router.post("/{request_id}/approve", response_model=AccessRequestDecisionResponse)
def approve_request(
    request_id: int,
    payload: AccessRequestApprove,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> AccessRequestDecisionResponse:
    """Protected endpoint: approve a pending request and create an active user with assigned role."""
    try:
        req, new_user, temp_password = approve_access_request(
            db,
            request_id=request_id,
            role_value=payload.role,
            review_note=payload.review_note,
            reviewer=current_user,
        )
    except AccessRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return AccessRequestDecisionResponse(
        request=_serialize_request(db, req),
        message=(
            f"Access request approved. Account created for {new_user.email} "
            f"with role '{new_user.role.value}'."
        ),
        created_user_email=new_user.email,
        assigned_role=new_user.role.value,
        temporary_password=temp_password,
    )


@router.post("/{request_id}/reject", response_model=AccessRequestDecisionResponse)
def reject_request(
    request_id: int,
    payload: AccessRequestReject,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> AccessRequestDecisionResponse:
    """Protected endpoint: reject a pending access request."""
    try:
        req = reject_access_request(
            db,
            request_id=request_id,
            review_note=payload.review_note,
            reviewer=current_user,
        )
    except AccessRequestError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return AccessRequestDecisionResponse(
        request=_serialize_request(db, req),
        message=f"Access request for {req.email} has been rejected.",
    )
