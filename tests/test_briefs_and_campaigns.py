"""Phase 2 tests: Event Brief CRUD, campaign recommendations, budgets, approval, RBAC, and CSRF."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.audit_log import AuditLog
from app.models.event_brief import EventBrief, PlanStatus
from tests.conftest import (
    TEST_ADVISOR_EMAIL,
    TEST_ADVISOR_PASSWORD,
    TEST_MARKETING_EMAIL,
    TEST_MARKETING_PASSWORD,
    login_client,
)

SAMPLE_BRIEF = {
    "event_type": "Info Session",
    "program": "M.S. in Data Science",
    "title": "Fall 2027 M.S. Data Science Virtual Info Session",
    "event_date": "2027-02-20",
    "event_time": "18:00",
    "target_audience": "Working professionals interested in applied machine learning and analytics",
    "registration_goal": 150,
    "paid_budget": 4500.0,
}


def _create_brief(client: TestClient, csrf: str, overrides: dict | None = None) -> dict:
    payload = dict(SAMPLE_BRIEF)
    if overrides:
        payload.update(overrides)
    resp = client.post("/api/briefs", json=payload, headers={"X-CSRF-Token": csrf})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_event_brief_create_list_get_and_edit_with_audit_logs(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    created = _create_brief(client, csrf)
    brief_id = created["id"]
    assert created["plan_status"] == "draft"
    assert created["paid_budget"] == 4500.0

    list_resp = client.get("/api/briefs")
    assert list_resp.status_code == 200
    assert any(b["id"] == brief_id for b in list_resp.json())

    get_resp = client.get(f"/api/briefs/{brief_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["title"] == SAMPLE_BRIEF["title"]

    # Dashboard HTML displays the created brief
    dash_html = client.get("/dashboard")
    assert dash_html.status_code == 200
    assert SAMPLE_BRIEF["title"] in dash_html.text

    updated_payload = dict(SAMPLE_BRIEF, title="Updated Fall 2027 Data Science Info Session", registration_goal=200)
    edit_resp = client.put(f"/api/briefs/{brief_id}", json=updated_payload, headers={"X-CSRF-Token": csrf})
    assert edit_resp.status_code == 200
    assert edit_resp.json()["title"] == "Updated Fall 2027 Data Science Info Session"
    assert edit_resp.json()["registration_goal"] == 200

    with db_session_factory() as db:
        logs = list(
            db.execute(
                select(AuditLog).where(AuditLog.event_brief_id == brief_id).order_by(AuditLog.id.asc())
            ).scalars().all()
        )
        assert [log.action for log in logs] == ["CREATE_BRIEF", "EDIT_BRIEF"]
        assert all(log.user_email == TEST_MARKETING_EMAIL for log in logs)


def test_event_brief_missing_required_fields_and_invalid_values(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}

    # Missing required fields
    missing = client.post("/api/briefs", json={"title": "Incomplete"}, headers=headers)
    assert missing.status_code == 422

    # Invalid registration goal (0 and negative)
    assert client.post("/api/briefs", json=dict(SAMPLE_BRIEF, registration_goal=0), headers=headers).status_code == 422
    assert client.post("/api/briefs", json=dict(SAMPLE_BRIEF, registration_goal=-10), headers=headers).status_code == 422

    # Negative paid budget
    assert client.post("/api/briefs", json=dict(SAMPLE_BRIEF, paid_budget=-1.0), headers=headers).status_code == 422

    # Invalid date/time format
    assert client.post("/api/briefs", json=dict(SAMPLE_BRIEF, event_date="not-a-date"), headers=headers).status_code == 422
    assert client.post("/api/briefs", json=dict(SAMPLE_BRIEF, event_time="99:99"), headers=headers).status_code == 422


def test_generate_campaign_recommendations_and_cpr_math(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    brief = _create_brief(client, csrf)

    gen_resp = client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers={"X-CSRF-Token": csrf})
    assert gen_resp.status_code == 200, gen_resp.text
    data = gen_resp.json()
    campaigns = data["campaigns"]
    summary = data["summary"]

    assert 4 <= len(campaigns) <= 6
    channels = {c["channel"] for c in campaigns}
    assert {"Meta Ads", "LinkedIn Ads", "Google Search", "Retargeting", "Organic Social Media", "Email Marketing"}.issubset(
        channels
    )

    for c in campaigns:
        if c["is_paid"]:
            expected = round(c["budget"] / c["cost_per_registration"], 1)
            assert c["estimated_registrations"] == expected
        else:
            assert c["budget"] == 0.0
            assert c["cost_per_registration"] == 0.0
            assert c["estimated_registrations"] > 0
            assert "baseline" in (c["estimate_note"] or "").lower()

    assert summary["total_selected_budget"] <= summary["paid_budget_limit"]
    assert summary["budget_exceeded"] is False


def test_zero_paid_budget_brief_generates_4_recommendations(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    brief = _create_brief(client, csrf, {"paid_budget": 0.0, "program": "B.S. Computer Science"})

    gen_resp = client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers={"X-CSRF-Token": csrf})
    assert gen_resp.status_code == 200
    data = gen_resp.json()
    assert len(data["campaigns"]) == 4
    assert data["summary"]["total_selected_budget"] == 0.0
    assert data["summary"]["total_estimated_registrations"] > 0


def test_organic_email_paid_budget_and_negative_budget_rejected(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}
    brief = _create_brief(client, csrf)
    campaigns = client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers=headers).json()["campaigns"]

    organic = next(c for c in campaigns if c["channel"] == "Organic Social Media")
    email = next(c for c in campaigns if c["channel"] == "Email Marketing")
    meta = next(c for c in campaigns if c["channel"] == "Meta Ads")

    # Organic & Email cannot receive paid budgets via PATCH or PUT
    assert client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{organic['id']}",
        json={"budget": 100.0},
        headers=headers,
    ).status_code == 422

    assert client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{email['id']}",
        json={"budget": 25.0},
        headers=headers,
    ).status_code == 422

    bulk_organic = client.put(
        f"/api/briefs/{brief['id']}/campaigns",
        json={"campaigns": [{"id": organic["id"], "is_selected": True, "budget": 50.0}]},
        headers=headers,
    )
    assert bulk_organic.status_code == 422

    # Negative budgets rejected on paid campaign too
    assert client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{meta['id']}",
        json={"budget": -100.0},
        headers=headers,
    ).status_code == 422


def test_budget_cap_enforced_and_selection_recalculates_metrics(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}
    brief = _create_brief(client, csrf, {"paid_budget": 2000.0, "registration_goal": 100})
    campaigns = client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers=headers).json()["campaigns"]
    meta = next(c for c in campaigns if c["channel"] == "Meta Ads")

    # Attempt to exceed budget cap via PATCH
    over_patch = client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{meta['id']}",
        json={"is_selected": True, "budget": 5000.0},
        headers=headers,
    )
    assert over_patch.status_code == 400
    assert "exceeds" in over_patch.json()["detail"].lower()

    # Attempt to exceed budget cap via bulk PUT (must roll back cleanly)
    over_bulk = client.put(
        f"/api/briefs/{brief['id']}/campaigns",
        json={
            "campaigns": [
                {"id": c["id"], "is_selected": True, "budget": 1000.0 if c["is_paid"] else 0.0}
                for c in campaigns
            ]
        },
        headers=headers,
    )
    assert over_bulk.status_code == 400

    # Verify DB still has original valid total
    current = client.get(f"/api/briefs/{brief['id']}/campaigns").json()
    assert current["summary"]["total_selected_budget"] <= 2000.0

    # Deselect Meta Ads and verify summary recalculates accurately
    deselect = client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{meta['id']}",
        json={"is_selected": False},
        headers=headers,
    )
    assert deselect.status_code == 200
    after = deselect.json()["summary"]
    assert after["selected_count"] == current["summary"]["selected_count"] - 1
    assert after["total_selected_budget"] < current["summary"]["total_selected_budget"]
    assert after["remaining_registrations_needed"] == round(
        max(0.0, 100.0 - after["total_estimated_registrations"]), 1
    )


def test_approval_restrictions_success_and_reset_after_edit(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}
    brief = _create_brief(client, csrf)

    # Cannot approve before generating campaigns
    no_camps = client.post(f"/api/briefs/{brief['id']}/campaigns/approve", headers=headers)
    assert no_camps.status_code == 400

    campaigns = client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers=headers).json()["campaigns"]

    # Deselect all campaigns -> cannot approve
    client.put(
        f"/api/briefs/{brief['id']}/campaigns",
        json={"campaigns": [{"id": c["id"], "is_selected": False, "budget": c["budget"]} for c in campaigns]},
        headers=headers,
    )
    none_selected = client.post(f"/api/briefs/{brief['id']}/campaigns/approve", headers=headers)
    assert none_selected.status_code == 400
    assert "at least one" in none_selected.json()["detail"].lower()

    # Re-select all and approve (also pass spoofed user_id to verify server ignores it)
    client.put(
        f"/api/briefs/{brief['id']}/campaigns",
        json={"campaigns": [{"id": c["id"], "is_selected": True, "budget": c["budget"]} for c in campaigns]},
        headers=headers,
    )
    approve_resp = client.post(
        f"/api/briefs/{brief['id']}/campaigns/approve",
        json={"user_id": 99999},
        headers=headers,
    )
    assert approve_resp.status_code == 200
    summary = approve_resp.json()["summary"]
    assert summary["plan_status"] == "approved"
    assert summary["plan_approved_by_email"] == TEST_MARKETING_EMAIL
    assert summary["plan_approved_at"] is not None

    # Editing a campaign after approval MUST reset status back to draft
    meta = next(c for c in campaigns if c["channel"] == "Meta Ads")
    edit_after = client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{meta['id']}",
        json={"budget": max(0.0, meta["budget"] - 100.0)},
        headers=headers,
    )
    assert edit_after.status_code == 200
    assert edit_after.json()["approval_reset"] is True
    assert edit_after.json()["summary"]["plan_status"] == "draft"
    assert edit_after.json()["summary"]["plan_approved_at"] is None

    # Re-approve, then edit the Event Brief -> MUST reset approval back to draft too
    assert client.post(f"/api/briefs/{brief['id']}/campaigns/approve", headers=headers).status_code == 200
    brief_edit = client.put(
        f"/api/briefs/{brief['id']}",
        json=dict(SAMPLE_BRIEF, paid_budget=1000.0),  # Lower below current selected paid budget!
        headers=headers,
    )
    assert brief_edit.status_code == 200
    assert brief_edit.json()["plan_status"] == "draft"

    # Approval now blocked because selected budgets exceed the lowered brief budget
    blocked = client.post(f"/api/briefs/{brief['id']}/campaigns/approve", headers=headers)
    assert blocked.status_code == 400
    assert "exceeds" in blocked.json()["detail"].lower()

    # Check audit log recorded approvals using authenticated user identity
    with db_session_factory() as db:
        actions = [
            row.action
            for row in db.execute(select(AuditLog).where(AuditLog.event_brief_id == brief["id"])).scalars().all()
        ]
        assert "CREATE_BRIEF" in actions
        assert "GENERATE_CAMPAIGNS" in actions
        assert "EDIT_CAMPAIGN" in actions
        assert "APPROVE_PLAN" in actions
        assert "EDIT_BRIEF" in actions


def test_launched_brief_is_locked_from_edits(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}
    brief = _create_brief(client, csrf)
    campaigns = client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers=headers).json()["campaigns"]

    with db_session_factory() as db:
        record = db.get(EventBrief, brief["id"])
        assert record is not None
        record.plan_status = PlanStatus.LAUNCHED
        db.commit()

    assert client.put(f"/api/briefs/{brief['id']}", json=SAMPLE_BRIEF, headers=headers).status_code == 409
    assert client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers=headers).status_code == 409
    assert client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{campaigns[0]['id']}",
        json={"is_selected": False},
        headers=headers,
    ).status_code == 409
    assert client.post(f"/api/briefs/{brief['id']}/campaigns/approve", headers=headers).status_code == 409


def test_phase2_rbac_and_csrf_on_actual_mutating_endpoints(client: TestClient) -> None:
    # Unauthenticated access rejected
    assert client.get("/api/briefs").status_code == 401
    assert client.post("/api/briefs", json=SAMPLE_BRIEF).status_code == 401

    # Marketing user sets up one brief & campaign, then verifies CSRF enforced on POST/PUT/PATCH
    mkt_csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    brief = _create_brief(client, mkt_csrf)
    campaigns = client.post(
        f"/api/briefs/{brief['id']}/campaigns/generate",
        headers={"X-CSRF-Token": mkt_csrf},
    ).json()["campaigns"]

    assert client.post("/api/briefs", json=SAMPLE_BRIEF).status_code == 403
    assert client.put(f"/api/briefs/{brief['id']}", json=SAMPLE_BRIEF).status_code == 403
    assert client.patch(f"/api/briefs/{brief['id']}/campaigns/{campaigns[0]['id']}", json={"is_selected": False}).status_code == 403
    assert client.put(
        f"/api/briefs/{brief['id']}/campaigns",
        json={"campaigns": [{"id": campaigns[0]["id"], "is_selected": True, "budget": campaigns[0]["budget"]}]},
    ).status_code == 403
    assert client.post(f"/api/briefs/{brief['id']}/campaigns/approve").status_code == 403

    # Log out Marketing User, sign in as Admissions Advisor -> HTTP 403 everywhere
    client.post("/api/auth/logout", headers={"X-CSRF-Token": mkt_csrf})
    adv_csrf = login_client(client, TEST_ADVISOR_EMAIL, TEST_ADVISOR_PASSWORD)
    adv_headers = {"X-CSRF-Token": adv_csrf}

    assert client.get("/api/briefs").status_code == 403
    assert client.get(f"/api/briefs/{brief['id']}").status_code == 403
    assert client.post("/api/briefs", json=SAMPLE_BRIEF, headers=adv_headers).status_code == 403
    assert client.put(f"/api/briefs/{brief['id']}", json=SAMPLE_BRIEF, headers=adv_headers).status_code == 403
    assert client.get(f"/api/briefs/{brief['id']}/campaigns").status_code == 403
    assert client.post(f"/api/briefs/{brief['id']}/campaigns/generate", headers=adv_headers).status_code == 403
    assert client.patch(
        f"/api/briefs/{brief['id']}/campaigns/{campaigns[0]['id']}",
        json={"is_selected": False},
        headers=adv_headers,
    ).status_code == 403
    assert client.post(f"/api/briefs/{brief['id']}/campaigns/approve", headers=adv_headers).status_code == 403

    # Advisor blocked from Phase 2 HTML pages too
    assert client.get("/briefs/new").status_code == 403
    assert client.get(f"/briefs/{brief['id']}").status_code == 403
    assert client.get(f"/briefs/{brief['id']}/campaigns").status_code == 403
