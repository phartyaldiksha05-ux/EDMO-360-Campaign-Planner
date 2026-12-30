"""Phase 1 tests: foundation, password security, sessions, RBAC, and DB persistence."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.auth.security import hash_password, hash_session_token, verify_password
from app.database import build_engine, init_db
from app.models.common import utc_now
from app.models.event_brief import EventBrief
from app.models.launch import LaunchRecord
from app.models.user import User, UserRole, UserSession
from tests.conftest import (
    TEST_ADVISOR_EMAIL,
    TEST_ADVISOR_PASSWORD,
    TEST_MARKETING_EMAIL,
    TEST_MARKETING_PASSWORD,
    login_client,
)


def test_health_check_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["institution"] == "Connected University"


def test_password_hashing_uses_unique_salt_and_verifies() -> None:
    raw = "StrongUniversityPass#2026"
    hash_one = hash_password(raw)
    hash_two = hash_password(raw)

    assert hash_one != raw
    assert hash_one != hash_two  # Random salt per hash
    assert verify_password(raw, hash_one) is True
    assert verify_password("WrongPassword", hash_one) is False
    assert verify_password(raw, "malformed-hash") is False


def test_unauthenticated_requests_are_rejected(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/dashboard/summary").status_code == 401

    # Unauthenticated HTML access redirects to /login
    page_resp = client.get("/dashboard", follow_redirects=False)
    assert page_resp.status_code == 302
    assert page_resp.headers["location"] == "/login"


def test_marketing_user_login_access_and_logout(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    me = me_resp.json()
    assert me["email"] == TEST_MARKETING_EMAIL
    assert me["role"] == "marketing_user"
    assert "password_hash" not in me

    summary_resp = client.get("/api/dashboard/summary")
    assert summary_resp.status_code == 200
    assert summary_resp.json() == {
        "total_briefs": 0,
        "approved_plans": 0,
        "launched_campaigns": 0,
        "audit_events": 0,
    }

    dash_resp = client.get("/dashboard")
    assert dash_resp.status_code == 200
    assert "Marketing Dashboard" in dash_resp.text

    # Logout without CSRF header must be blocked with 403
    no_csrf_logout = client.post("/api/auth/logout")
    assert no_csrf_logout.status_code == 403

    # Logout with valid CSRF header deletes session and invalidates subsequent requests
    logout_resp = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout_resp.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_admissions_advisor_receives_403_on_api_and_ui(client: TestClient) -> None:
    login_resp = client.post(
        "/api/auth/login",
        json={"email": TEST_ADVISOR_EMAIL, "password": TEST_ADVISOR_PASSWORD},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["redirect_url"] == "/forbidden"

    # Advisor can confirm their own identity, but cannot access Campaign Planner APIs
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["role"] == "admissions_advisor"

    api_resp = client.get("/api/dashboard/summary")
    assert api_resp.status_code == 403

    page_resp = client.get("/dashboard")
    assert page_resp.status_code == 403
    assert "Access Restricted" in page_resp.text


def test_invalid_login_and_inactive_user_rejected(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    bad_resp = client.post(
        "/api/auth/login",
        json={"email": TEST_MARKETING_EMAIL, "password": "incorrect-password"},
    )
    assert bad_resp.status_code == 401

    with db_session_factory() as db:
        inactive_user = User(
            email="inactive@connected.example.edu",
            full_name="Inactive User",
            role=UserRole.MARKETING_USER,
            password_hash=hash_password("SomePass!23"),
            is_active=False,
        )
        db.add(inactive_user)
        db.commit()

    inactive_resp = client.post(
        "/api/auth/login",
        json={"email": "inactive@connected.example.edu", "password": "SomePass!23"},
    )
    assert inactive_resp.status_code == 401


def test_expired_session_is_rejected_and_cleaned_up(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    raw_cookie = client.cookies.get("edmo360_session")
    assert raw_cookie is not None

    with db_session_factory() as db:
        sess = db.execute(
            select(UserSession).where(UserSession.token_hash == hash_session_token(raw_cookie))
        ).scalar_one()
        sess.expires_at = utc_now() - timedelta(minutes=5)
        db.commit()

    assert client.get("/api/auth/me").status_code == 401

    with db_session_factory() as db:
        remaining = db.execute(
            select(UserSession).where(UserSession.token_hash == hash_session_token(raw_cookie))
        ).scalar_one_or_none()
        assert remaining is None


def test_sqlite_persistence_across_restart_and_unique_constraints(
    test_db_path: Path,
    db_session_factory: sessionmaker[Session],
) -> None:
    with db_session_factory() as db:
        user = db.execute(select(User).where(User.email == TEST_MARKETING_EMAIL)).scalar_one()
        brief = EventBrief(
            event_type="Info Session",
            program="M.S. Data Science",
            title="Fall Data Science Virtual Open House",
            event_date="2027-02-15",
            event_time="18:00",
            target_audience="Working professionals interested in analytics",
            registration_goal=150,
            paid_budget=4500.0,
            created_by_id=user.id,
        )
        db.add(brief)
        db.commit()
        brief_id = brief.id
        user_id = user.id

        # First launch record succeeds
        launch1 = LaunchRecord(
            event_brief_id=brief_id,
            status="launched",
            total_budget=3000.0,
            total_estimated_registrations=90.0,
            launched_by_id=user_id,
        )
        db.add(launch1)
        db.commit()

        # Duplicate launch record for same brief must violate DB unique constraint
        launch2 = LaunchRecord(
            event_brief_id=brief_id,
            status="launched",
            total_budget=3000.0,
            total_estimated_registrations=90.0,
            launched_by_id=user_id,
        )
        db.add(launch2)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    # Open a brand-new engine & session pointing to the same SQLite file (simulates restart)
    restarted_engine = build_engine(f"sqlite:///{test_db_path.as_posix()}")
    init_db(restarted_engine)
    restarted_factory = sessionmaker(bind=restarted_engine, expire_on_commit=False)
    try:
        with restarted_factory() as fresh_db:
            persisted = fresh_db.get(EventBrief, brief_id)
            assert persisted is not None
            assert persisted.title == "Fall Data Science Virtual Open House"
            assert persisted.paid_budget == 4500.0
    finally:
        restarted_engine.dispose()
