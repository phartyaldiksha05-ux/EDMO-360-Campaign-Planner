"""Phase 3 & 4 integration tests: Content Studio, approval gates, simulated launch, audit logs, and RBAC."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.audit_log import AuditLog
from app.models.launch import LaunchItem, LaunchRecord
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


def _setup_approved_brief(client: TestClient, headers: dict[str, str]) -> tuple[int, list[dict]]:
    brief = client.post("/api/briefs", json=SAMPLE_BRIEF, headers=headers).json()
    bid = brief["id"]
    campaigns = client.post(f"/api/briefs/{bid}/campaigns/generate", headers=headers).json()["campaigns"]
    assert client.post(f"/api/briefs/{bid}/campaigns/approve", headers=headers).status_code == 200
    return bid, campaigns


def test_asset_generation_requires_approved_plan_and_creates_all_types(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}

    brief = client.post("/api/briefs", json=SAMPLE_BRIEF, headers=headers).json()
    bid = brief["id"]
    client.post(f"/api/briefs/{bid}/campaigns/generate", headers=headers)

    # Blocked while plan is still draft
    assert client.post(f"/api/briefs/{bid}/assets/generate", headers=headers).status_code == 400

    # Approve plan -> generation now succeeds
    client.post(f"/api/briefs/{bid}/campaigns/approve", headers=headers)
    gen_resp = client.post(f"/api/briefs/{bid}/assets/generate", headers=headers)
    assert gen_resp.status_code == 200, gen_resp.text
    data = gen_resp.json()
    assets = data["assets"]

    # 6 selected campaigns -> 6 ad copies + 1 landing page + 1 registration form = 8 assets
    assert len(assets) == 8
    assert sum(1 for a in assets if a["asset_type"] == "ad_copy") == 6
    assert sum(1 for a in assets if a["asset_type"] == "landing_page") == 1
    assert sum(1 for a in assets if a["asset_type"] == "registration_form") == 1
    assert all(a["status"] == "draft" for a in assets)
    assert all(a["validation_passed"] is True for a in assets)


def test_validation_blocks_asset_approval_and_edit_resets_approved_status(client: TestClient) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}
    bid, _camps = _setup_approved_brief(client, headers)
    assets = client.post(f"/api/briefs/{bid}/assets/generate", headers=headers).json()["assets"]

    google_ad = next(a for a in assets if a["channel"] == "Google Search")
    reg_form = next(a for a in assets if a["asset_type"] == "registration_form")
    landing = next(a for a in assets if a["asset_type"] == "landing_page")

    # 1. Approve valid Google ad, then edit to exceed 30-char headline -> resets to draft & blocks re-approval (422)
    assert client.post(f"/api/assets/{google_ad['id']}/approve", headers=headers).status_code == 200
    bad_g_content = dict(google_ad["content_json"], headlines=["This Headline Clearly Exceeds Thirty Characters"])
    edited_g = client.put(
        f"/api/assets/{google_ad['id']}",
        json={"content_json": bad_g_content},
        headers=headers,
    )
    assert edited_g.status_code == 200
    assert edited_g.json()["status"] == "draft"
    assert edited_g.json()["validation_passed"] is False

    blocked_g = client.post(f"/api/assets/{google_ad['id']}/approve", headers=headers)
    assert blocked_g.status_code == 422
    assert any(e["rule"] == "google_headline_limit" for e in blocked_g.json()["detail"]["errors"])

    # 2. Landing page containing guaranteed admission promise -> blocked with 422
    bad_lp = dict(landing["content_json"], overview="Attend this event for guaranteed admission to Connected U.")
    client.put(f"/api/assets/{landing['id']}", json={"content_json": bad_lp}, headers=headers)
    blocked_lp = client.post(f"/api/assets/{landing['id']}/approve", headers=headers)
    assert blocked_lp.status_code == 422
    assert any(e["rule"] == "no_guaranteed_outcomes" for e in blocked_lp.json()["detail"]["errors"])

    # 3. Registration form missing email consent checkbox -> blocked with 422
    stripped_fields = [f for f in reg_form["content_json"]["fields"] if f["type"] != "checkbox"]
    bad_form = dict(reg_form["content_json"], fields=stripped_fields)
    client.put(f"/api/assets/{reg_form['id']}", json={"content_json": bad_form}, headers=headers)
    blocked_form = client.post(f"/api/assets/{reg_form['id']}/approve", headers=headers)
    assert blocked_form.status_code == 422
    assert any(e["rule"] == "email_consent_required" for e in blocked_form.json()["detail"]["errors"])

    # 4. Regenerate restores compliant copy & increments variant index
    regen_g = client.post(f"/api/assets/{google_ad['id']}/regenerate", headers=headers)
    assert regen_g.status_code == 200
    assert regen_g.json()["variant_index"] == 1
    assert regen_g.json()["validation_passed"] is True
    assert client.post(f"/api/assets/{google_ad['id']}/approve", headers=headers).status_code == 200


def test_full_launch_gates_simulated_launch_duplicate_block_and_audit_logs(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    headers = {"X-CSRF-Token": csrf}
    bid, _camps = _setup_approved_brief(client, headers)

    # Cannot launch before assets exist
    assert client.post(f"/api/briefs/{bid}/launch", headers=headers).status_code == 400

    assets = client.post(f"/api/briefs/{bid}/assets/generate", headers=headers).json()["assets"]
    # Cannot launch while assets are still draft
    assert client.post(f"/api/briefs/{bid}/launch", headers=headers).status_code == 400

    # Approve every single asset
    for asset in assets:
        resp = client.post(f"/api/assets/{asset['id']}/approve", headers=headers)
        assert resp.status_code == 200, resp.text

    # Readiness checklist now passes completely
    status_resp = client.get(f"/api/briefs/{bid}/launch/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["ready_to_launch"] is True

    # Launch succeeds!
    launch_resp = client.post(f"/api/briefs/{bid}/launch", headers=headers)
    assert launch_resp.status_code == 200, launch_resp.text
    receipt = launch_resp.json()
    assert receipt["status"] == "launched"
    assert receipt["launched_by_email"] == TEST_MARKETING_EMAIL
    assert receipt["total_budget"] == 4500.0
    assert len(receipt["items"]) == 6

    # Duplicate launch MUST return 409 Conflict
    dup = client.post(f"/api/briefs/{bid}/launch", headers=headers)
    assert dup.status_code == 409

    # Assets are locked after launch
    assert client.put(
        f"/api/assets/{assets[0]['id']}",
        json={"content_json": assets[0]["content_json"]},
        headers=headers,
    ).status_code == 409
    assert client.post(f"/api/assets/{assets[0]['id']}/regenerate", headers=headers).status_code == 409

    # Verify persistent LaunchRecord + LaunchItems
    with db_session_factory() as db:
        lr = db.execute(select(LaunchRecord).where(LaunchRecord.event_brief_id == bid)).scalar_one()
        items = list(db.execute(select(LaunchItem).where(LaunchItem.launch_id == lr.id)).scalars().all())
        assert len(items) == 6

        actions = {
            row.action
            for row in db.execute(select(AuditLog).where(AuditLog.event_brief_id == bid)).scalars().all()
        }
        assert {"GENERATE_ASSETS", "APPROVE_ASSET", "LAUNCH_CAMPAIGN"}.issubset(actions)

    # Audit log API filter works
    launch_logs = client.get(f"/api/audit-logs?brief_id={bid}&action=LAUNCH_CAMPAIGN")
    assert launch_logs.status_code == 200
    assert len(launch_logs.json()) == 1
    assert launch_logs.json()[0]["user_email"] == TEST_MARKETING_EMAIL

    # Launches overview endpoint lists completed launch
    assert any(r["event_brief_id"] == bid for r in client.get("/api/launches").json())


def test_phase3_and_phase4_rbac_and_csrf_enforced(client: TestClient) -> None:
    mkt_csrf = login_client(client, TEST_MARKETING_EMAIL, TEST_MARKETING_PASSWORD)
    mkt_headers = {"X-CSRF-Token": mkt_csrf}
    bid, _camps = _setup_approved_brief(client, mkt_headers)
    assets = client.post(f"/api/briefs/{bid}/assets/generate", headers=mkt_headers).json()["assets"]
    aid = assets[0]["id"]

    # Missing CSRF blocked on mutating Phase 3/4 endpoints
    assert client.post(f"/api/briefs/{bid}/assets/generate").status_code == 403
    assert client.put(f"/api/assets/{aid}", json={"content_json": assets[0]["content_json"]}).status_code == 403
    assert client.post(f"/api/assets/{aid}/regenerate").status_code == 403
    assert client.post(f"/api/assets/{aid}/approve").status_code == 403
    assert client.post(f"/api/briefs/{bid}/launch").status_code == 403

    # Sign out & log in as Admissions Advisor -> HTTP 403 across ALL Phase 3 & 4 APIs and HTML pages
    client.post("/api/auth/logout", headers=mkt_headers)
    adv_csrf = login_client(client, TEST_ADVISOR_EMAIL, TEST_ADVISOR_PASSWORD)
    adv_headers = {"X-CSRF-Token": adv_csrf}

    assert client.get(f"/api/briefs/{bid}/assets").status_code == 403
    assert client.post(f"/api/briefs/{bid}/assets/generate", headers=adv_headers).status_code == 403
    assert client.get(f"/api/assets/{aid}").status_code == 403
    assert client.put(f"/api/assets/{aid}", json={"content_json": {}}, headers=adv_headers).status_code == 403
    assert client.post(f"/api/assets/{aid}/regenerate", headers=adv_headers).status_code == 403
    assert client.post(f"/api/assets/{aid}/approve", headers=adv_headers).status_code == 403
    assert client.get(f"/api/briefs/{bid}/launch/status").status_code == 403
    assert client.post(f"/api/briefs/{bid}/launch", headers=adv_headers).status_code == 403
    assert client.get("/api/launches").status_code == 403
    assert client.get("/api/audit-logs").status_code == 403

    assert client.get("/content-studio").status_code == 403
    assert client.get(f"/briefs/{bid}/assets").status_code == 403
    assert client.get("/launch-center").status_code == 403
    assert client.get(f"/briefs/{bid}/launch").status_code == 403
    assert client.get("/audit-logs").status_code == 403
