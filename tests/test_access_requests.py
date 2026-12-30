"""Tests for the secure Request Access feature and admin approval workflow."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import init_db
from app.models.access_request import AccessRequest, AccessRequestStatus
from app.models.audit_log import AuditLog
from app.models.user import User, UserRole
from tests.conftest import (
    TEST_ADVISOR_EMAIL,
    TEST_ADVISOR_PASSWORD,
    TEST_MARKETING_EMAIL,
    TEST_MARKETING_PASSWORD,
    login_client,
)

VALID_REQUEST = {
    "full_name": "Jordan Alvarez",
    "email": "jordan.alvarez@connected.example.edu",
    "reason": "Collaborating on the Spring 2027 graduate engineering info sessions.",
}


def test_public_request_access_valid_issues_no_session_and_logs_audit(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    resp = client.post("/api/access-requests", json=VALID_REQUEST)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "pending"
    assert "edmo360_session" not in resp.cookies
    assert client.get("/api/auth/me").status_code == 401

    with db_session_factory() as db:
        req = db.get(AccessRequest, body["id"])
        assert req is not None
        assert req.status == AccessRequestStatus.PENDING
        assert req.assigned_role is None
        assert req.email == VALID_REQUEST["email"]

        audit = db.execute(
            select(AuditLog).where(
                AuditLog.action == "SUBMIT_ACCESS_REQUEST",
                AuditLog.entity_id == req.id,
            )
        ).scalar_one()
        assert audit.user_id is None
        assert audit.user_email == VALID_REQUEST["email"]


def test_invalid_duplicate_and_role_injection_requests_rejected(client: TestClient) -> None:
    # Missing fields / bad email / short reason
    assert client.post("/api/access-requests", json={}).status_code == 422
    assert client.post(
        "/api/access-requests",
        json=dict(VALID_REQUEST, email="not-an-email"),
    ).status_code == 422
    assert client.post(
        "/api/access-requests",
        json=dict(VALID_REQUEST, reason="short"),
    ).status_code == 422

    # Requesters must NEVER be allowed to pass a role field
    role_attempt = client.post(
        "/api/access-requests",
        json=dict(VALID_REQUEST, role="marketing_user"),
    )
    assert role_attempt.status_code == 422

    # Existing account email rejected
    existing_email = client.post(
        "/api/access-requests",
        json=dict(VALID_REQUEST, email=TEST_MARKETING_EMAIL),
    )
    assert existing_email.status_code == 409

    # First valid submission succeeds; duplicate pending request rejected (case-insensitive)
    assert client.post("/api/access-requests", json=VALID_REQUEST).status_code == 201
    dup = client.post(
        "/api/access-requests",
        json=dict(VALID_REQUEST, email=VALID_REQUEST["email"].upper()),
    )
    assert dup.status_code == 409
    assert "pending" in dup.json()["detail"].lower()


def test_unauthorized_and_advisor_access_blocked(client: TestClient) -> None:
    req_id = client.post("/api/access-requests", json=VALID_REQUEST).json()["id"]

    # Unauthenticated blocked
    assert client.get("/api/access-requests").status_code == 401
    assert client.post(f"/api/access-requests/{req_id}/approve", json={}).status_code == 401
    assert client.post(f"/api/access-requests/{req_id}/reject", json={}).status_code == 401
    page_redirect = client.get("/access-requests", follow_redirects=False)
    assert page_redirect.status_code == 302
    assert page_redirect.headers["location"] == "/login"

    # Admissions Advisor blocked with HTTP 403 on API and UI
    adv_csrf = login_client(client, TEST_ADVISOR_EMAIL, TEST_ADVISOR_PASSWORD)
    adv_headers = {"X-CSRF-Token": adv_csrf}
    assert client.get("/api/access-requests").status_code == 403
    assert client.post(f"/api/access-requests/{req_id}/approve", json={}, headers=adv_headers).status_code == 403
    assert client.post(f"/api/access-requests/{req_id}/reject", json={}, headers=adv_headers).status_code == 403
    assert client.get("/access-requests").status_code == 403


def test_approve_defaults_to_restricted_advisor_and_blocks_reprocessing(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    req_id = client.post("/api/access-requests", json=VALID_REQUEST).json()["id"]
    mkt_csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    mkt_headers = {"X-CSRF-Token": mkt_csrf}

    # CSRF required on approve
    assert client.post(f"/api/access-requests/{req_id}/approve", json={}).status_code == 403

    # Approve with default payload -> must assign least-privilege admissions_advisor!
    approve_resp = client.post(
        f"/api/access-requests/{req_id}/approve",
        json={"review_note": "Approved for inquiry visibility only."},
        headers=mkt_headers,
    )
    assert approve_resp.status_code == 200, approve_resp.text
    data = approve_resp.json()
    assert data["assigned_role"] == "admissions_advisor"
    assert data["created_user_email"] == VALID_REQUEST["email"]
    assert data["request"]["status"] == "approved"
    assert "password_hash" not in str(data)
    temp_pw = data["temporary_password"]
    assert temp_pw and len(temp_pw) >= 12

    # List endpoint never exposes password hashes or temporary passwords
    listing = client.get("/api/access-requests").json()
    assert "password_hash" not in str(listing)
    assert temp_pw not in str(listing)

    # Cannot approve or reject an already processed request
    assert client.post(
        f"/api/access-requests/{req_id}/approve",
        json={"role": "marketing_user"},
        headers=mkt_headers,
    ).status_code == 409
    assert client.post(
        f"/api/access-requests/{req_id}/reject",
        json={},
        headers=mkt_headers,
    ).status_code == 409

    # Audit entry records reviewer identity & assigned role, NEVER password/hash
    with db_session_factory() as db:
        new_user = db.execute(select(User).where(User.email == VALID_REQUEST["email"])).scalar_one()
        assert new_user.is_active is True
        assert new_user.role == UserRole.ADMISSIONS_ADVISOR
        assert new_user.password_hash.startswith("scrypt$")

        audit = db.execute(
            select(AuditLog).where(
                AuditLog.action == "APPROVE_ACCESS_REQUEST",
                AuditLog.entity_id == req_id,
            )
        ).scalar_one()
        assert audit.user_email == TEST_MARKETING_EMAIL
        assert audit.details_json["assigned_role"] == "admissions_advisor"
        assert temp_pw not in str(audit.details_json)

    # Newly created Admissions Advisor can log in, yet remains blocked from planner (403)
    client.post("/api/auth/logout", headers=mkt_headers)
    login_client(client, VALID_REQUEST["email"], temp_pw)
    assert client.get("/dashboard").status_code == 403
    assert client.get("/api/briefs").status_code == 403
    assert client.get("/api/access-requests").status_code == 403


def test_approve_marketing_role_and_reject_workflow(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    mkt_csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    mkt_headers = {"X-CSRF-Token": mkt_csrf}

    # Request 1 -> approve explicitly as marketing_user
    r1 = client.post(
        "/api/access-requests",
        json={
            "full_name": "Elena Rostova",
            "email": "elena.rostova@connected.example.edu",
            "reason": "Joining the enrollment marketing team for Fall campaigns.",
        },
    ).json()["id"]

    # Request 2 -> reject
    r2 = client.post(
        "/api/access-requests",
        json={
            "full_name": "Sam External",
            "email": "sam.external@other.example.edu",
            "reason": "Requesting access to inspect university event campaigns.",
        },
    ).json()["id"]

    app_r1 = client.post(
        f"/api/access-requests/{r1}/approve",
        json={"role": "marketing_user"},
        headers=mkt_headers,
    )
    assert app_r1.status_code == 200
    assert app_r1.json()["assigned_role"] == "marketing_user"
    elena_pw = app_r1.json()["temporary_password"]

    # CSRF enforced on reject
    assert client.post(f"/api/access-requests/{r2}/reject", json={}).status_code == 403

    rej_r2 = client.post(
        f"/api/access-requests/{r2}/reject",
        json={"review_note": "Outside enrollment department."},
        headers=mkt_headers,
    )
    assert rej_r2.status_code == 200
    assert rej_r2.json()["request"]["status"] == "rejected"

    # Cannot approve a rejected request
    assert client.post(
        f"/api/access-requests/{r2}/approve",
        json={"role": "admissions_advisor"},
        headers=mkt_headers,
    ).status_code == 409

    with db_session_factory() as db:
        assert db.execute(select(User).where(User.email == "sam.external@other.example.edu")).scalar_one_or_none() is None
        audit_rej = db.execute(
            select(AuditLog).where(
                AuditLog.action == "REJECT_ACCESS_REQUEST",
                AuditLog.entity_id == r2,
            )
        ).scalar_one()
        assert audit_rej.user_email == TEST_MARKETING_EMAIL

    # Elena (explicitly approved as marketing_user) can sign in and access planner
    client.post("/api/auth/logout", headers=mkt_headers)
    login_client(client, "elena.rostova@connected.example.edu", elena_pw)
    assert client.get("/dashboard").status_code == 200
    assert client.get("/api/briefs").status_code == 200


def test_sqlite_legacy_audit_logs_migration_preserves_rows(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    with eng.begin() as conn:
        conn.exec_driver_sql(
            """
            CREATE TABLE users (
                id INTEGER NOT NULL PRIMARY KEY,
                email VARCHAR(255) NOT NULL UNIQUE,
                full_name VARCHAR(120) NOT NULL,
                role VARCHAR(32) NOT NULL,
                password_hash VARCHAR(512) NOT NULL,
                is_active BOOLEAN NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )
        conn.exec_driver_sql(
            """
            CREATE TABLE audit_logs (
                id INTEGER NOT NULL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                user_email VARCHAR(255) NOT NULL,
                action VARCHAR(64) NOT NULL,
                entity_type VARCHAR(64) NOT NULL,
                entity_id INTEGER NOT NULL,
                event_brief_id INTEGER,
                summary TEXT NOT NULL,
                details_json JSON NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )
        conn.exec_driver_sql(
            "INSERT INTO users VALUES (1, 'a@connected.example.edu', 'A', 'marketing_user', 'scrypt$x', 1, '2026-01-01 00:00:00')"
        )
        conn.exec_driver_sql(
            "INSERT INTO audit_logs VALUES (1, 1, 'a@connected.example.edu', 'CREATE_BRIEF', 'event_brief', 1, NULL, 'Old row', '{}', '2026-01-01 00:00:00')"
        )

    init_db(eng)
    with eng.begin() as conn:
        cols = conn.exec_driver_sql("PRAGMA table_info(audit_logs)").fetchall()
        user_id_col = next(c for c in cols if c[1] == "user_id")
        assert user_id_col[3] == 0  # now nullable!
        rows = conn.exec_driver_sql("SELECT summary FROM audit_logs").fetchall()
        assert rows == [("Old row",)]
    eng.dispose()
