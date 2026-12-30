"""Shared Pytest fixtures using an isolated SQLite database per test."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.auth.security import hash_password
from app.database import build_engine, get_db, init_db
from app.main import create_app
from app.models.user import User, UserRole

TEST_MARKETING_EMAIL = "marketing.test@connected.example.edu"
TEST_MARKETING_PASSWORD = "TestMarketing!Pass99"
TEST_ADVISOR_EMAIL = "advisor.test@connected.example.edu"
TEST_ADVISOR_PASSWORD = "TestAdvisor!Pass99"


@pytest.fixture()
def test_db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_edmo360.db"


@pytest.fixture()
def db_session_factory(test_db_path: Path) -> Generator[sessionmaker[Session], None, None]:
    db_url = f"sqlite:///{test_db_path.as_posix()}"
    test_engine = build_engine(db_url)
    init_db(test_engine)
    factory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    # Seed isolated fictional test accounts
    with factory() as session:
        marketing = User(
            email=TEST_MARKETING_EMAIL,
            full_name="Maya Patel",
            role=UserRole.MARKETING_USER,
            password_hash=hash_password(TEST_MARKETING_PASSWORD),
            is_active=True,
        )
        advisor = User(
            email=TEST_ADVISOR_EMAIL,
            full_name="Daniel Brooks",
            role=UserRole.ADMISSIONS_ADVISOR,
            password_hash=hash_password(TEST_ADVISOR_PASSWORD),
            is_active=True,
        )
        session.add_all([marketing, advisor])
        session.commit()

    yield factory
    test_engine.dispose()


@pytest.fixture()
def client(db_session_factory: sessionmaker[Session]) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def login_client(client: TestClient, email: str, password: str) -> str:
    """Sign in via API and return the session CSRF token."""
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["csrf_token"]
