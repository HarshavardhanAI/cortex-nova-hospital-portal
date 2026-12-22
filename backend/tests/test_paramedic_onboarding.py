def _admin_login(client, email="chief@cortexnova.local", password="ChiefPassword123!"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_full_paramedic_onboarding_and_ingestion_lifecycle(client):
    # 1. Invalid admin login rejected
    bad_login = _admin_login(client, password="WrongPassword!")
    assert bad_login.status_code == 401

    # Valid admin login succeeds
    good_login = _admin_login(client)
    assert good_login.status_code == 200
    admin_token = good_login.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 2. Paramedic signup creates PENDING request + returns claim_secret once
    signup_payload = {
        "name": "Alex Rivera",
        "email": "alex.rivera@ems.local",
        "hospital": "Cortex Nova General Hospital",
        "device_id": "android-pixel-01",
    }
    s1 = client.post("/api/v1/paramedics/signup", json=signup_payload)
    assert s1.status_code == 201
    s1_data = s1.json()
    assert s1_data["status"] == "PENDING"
    assert s1_data["claim_secret"]
    req_id = s1_data["request_id"]
    old_secret = s1_data["claim_secret"]

    # Duplicate pending submission rotates claim_secret and does not create spam rows
    s2 = client.post("/api/v1/paramedics/signup", json=signup_payload)
    assert s2.status_code == 201
    s2_data = s2.json()
    assert s2_data["request_id"] == req_id
    new_secret = s2_data["claim_secret"]
    assert new_secret != old_secret

    # 3. Wrong claim_secret on status check returns 401 (token theft blocked)
    wrong = client.post(
        "/api/v1/paramedics/status",
        json={"request_id": req_id, "claim_secret": old_secret},
    )
    assert wrong.status_code == 401

    # 4. Status check while PENDING returns no token
    pending_status = client.post(
        "/api/v1/paramedics/status",
        json={"request_id": req_id, "claim_secret": new_secret},
    )
    assert pending_status.status_code == 200
    assert pending_status.json()["status"] == "PENDING"
    assert pending_status.json().get("access_token") is None

    # 5. Unapproved upload rejected with 401
    note_payload = {
        "resourceType": "ClinicalNote",
        "encounterId": "ENC-PARAMEDIC-001",
        "auditHash": "UNSEALED-OFFLINE",
        "title": "Chest Pain Handover",
        "chiefComplaint": "Chest pain",
        "unit": "Medic 7",
        "clinician": "Alex Rivera",
        "patient": {"name": "Jane Doe", "patient_id": "PT-901"},
        "entry": [],
    }
    unauth_ingest = client.post("/api/v1/records/ingest", json=note_payload)
    assert unauth_ingest.status_code == 401

    # Admin sees pending request
    req_list = client.get("/api/v1/paramedics/requests?status=PENDING", headers=admin_headers)
    assert req_list.status_code == 200
    assert req_list.json()["pending_count"] == 1
    assert req_list.json()["items"][0]["request_id"] == req_id

    # 6. Admin Accepts request
    accept = client.post(f"/api/v1/paramedics/requests/{req_id}/accept", headers=admin_headers)
    assert accept.status_code == 200
    assert accept.json()["status"] == "APPROVED"

    # First claim returns access_token once
    claim1 = client.post(
        "/api/v1/paramedics/status",
        json={"request_id": req_id, "claim_secret": new_secret},
    )
    assert claim1.status_code == 200
    c1_data = claim1.json()
    assert c1_data["status"] == "APPROVED"
    bearer_token = c1_data["access_token"]
    assert bearer_token
    assert c1_data["paramedic"]["name"] == "Alex Rivera"

    # Second claim does NOT re-expose raw token
    claim2 = client.post(
        "/api/v1/paramedics/status",
        json={"request_id": req_id, "claim_secret": new_secret},
    )
    assert claim2.status_code == 200
    assert claim2.json()["status"] == "APPROVED"
    assert claim2.json().get("access_token") is None
    assert claim2.json()["token_already_claimed"] is True

    # /me check succeeds while active
    me_ok = client.get("/api/v1/paramedics/me", headers={"Authorization": f"Bearer {bearer_token}"})
    assert me_ok.status_code == 200
    assert me_ok.json()["status"] == "APPROVED"

    # Authenticated ingest succeeds
    ing1 = client.post(
        "/api/v1/records/ingest",
        json=note_payload,
        headers={"Authorization": f"Bearer {bearer_token}"},
    )
    assert ing1.status_code == 201
    record_id = ing1.json()["record_id"]

    # Retry deduplicates cleanly
    ing2 = client.post(
        "/api/v1/records/ingest",
        json=note_payload,
        headers={"Authorization": f"Bearer {bearer_token}"},
    )
    assert ing2.status_code == 200
    assert ing2.json()["record_id"] == record_id

    # Admin sees submitted_by metadata and PDF renders
    detail = client.get(f"/api/v1/records/{record_id}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["submitted_by_name"] == "Alex Rivera"
    assert detail.json()["submitted_by_hospital"] == "Cortex Nova General Hospital"

    pdf = client.get(f"/api/v1/records/{record_id}/pdf", headers=admin_headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content[:4] == b"%PDF"

    # 7. Admin Revokes paramedic -> old bearer token immediately rejected
    revoke = client.post(f"/api/v1/paramedics/requests/{req_id}/revoke", headers=admin_headers)
    assert revoke.status_code == 200
    assert revoke.json()["status"] == "REVOKED"

    me_revoked = client.get("/api/v1/paramedics/me", headers={"Authorization": f"Bearer {bearer_token}"})
    assert me_revoked.status_code == 401

    ingest_revoked = client.post(
        "/api/v1/records/ingest",
        json={**note_payload, "encounterId": "ENC-PARAMEDIC-002"},
        headers={"Authorization": f"Bearer {bearer_token}"},
    )
    assert ingest_revoked.status_code == 401


def test_reject_and_resubmit_flow(client):
    admin_token = _admin_login(client).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    payload = {
        "name": "Sam Patel",
        "email": "sam.patel@ems.local",
        "hospital": "Cortex Nova General Hospital",
        "device_id": "android-galaxy-09",
    }
    s1 = client.post("/api/v1/paramedics/signup", json=payload).json()
    req_id = s1["request_id"]
    secret1 = s1["claim_secret"]

    rej = client.post(
        f"/api/v1/paramedics/requests/{req_id}/reject",
        json={"reason": "Unverified badge number"},
        headers=admin_headers,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    st = client.post(
        "/api/v1/paramedics/status",
        json={"request_id": req_id, "claim_secret": secret1},
    )
    assert st.status_code == 200
    assert st.json()["status"] == "REJECTED"
    assert st.json()["rejection_reason"] == "Unverified badge number"
    assert st.json().get("access_token") is None

    # Resubmission creates a clean PENDING request
    s2 = client.post("/api/v1/paramedics/signup", json=payload)
    assert s2.status_code == 201
    assert s2.json()["status"] == "PENDING"
    assert s2.json()["request_id"] != req_id
