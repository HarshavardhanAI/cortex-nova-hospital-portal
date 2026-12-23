def _login(client, email: str, password: str):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_and_me_for_all_roles(client):
    for email, pwd, expected_role in [
        ("admin", "12345678", "CHIEF_DOCTOR"),
        ("doctor@cortexnova.local", "DoctorPassword123!", "DOCTOR"),
        ("nurse@cortexnova.local", "NursePassword123!", "NURSE"),
    ]:
        resp = _login(client, email, pwd)
        assert resp.status_code == 200
        body = resp.json()
        assert body["user"]["role"] == expected_role
        assert "access_token" in body
        assert "csrf_token" in body

        me_resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["email"] == email


def test_invalid_login_rejected(client):
    resp = _login(client, "admin", "WrongPassword!")
    assert resp.status_code == 401


def test_refresh_rotation_and_csrf(client):
    login_resp = _login(client, "doctor@cortexnova.local", "DoctorPassword123!")
    assert login_resp.status_code == 200
    csrf = login_resp.json()["csrf_token"]

    # Missing CSRF header should fail with 403 when refresh_token cookie is present
    no_csrf = client.post("/api/v1/auth/refresh")
    assert no_csrf.status_code == 403

    # Valid CSRF header rotates refresh token
    refreshed = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert refreshed.status_code == 200
    new_csrf = refreshed.json()["csrf_token"]

    # Logout revokes session
    logout_resp = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": new_csrf})
    assert logout_resp.status_code == 200

    # Refresh after logout fails (cookies & CSRF cleared)
    after_logout = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf})
    assert after_logout.status_code in (401, 403)


def test_staff_rbac_enforcement(client):
    chief_token = _login(client, "admin", "12345678").json()["access_token"]
    doc_token = _login(client, "doctor@cortexnova.local", "DoctorPassword123!").json()["access_token"]
    nurse_token = _login(client, "nurse@cortexnova.local", "NursePassword123!").json()["access_token"]

    # Doctor and Nurse cannot list or create staff or view audit logs
    for token in (doc_token, nurse_token):
        assert client.get("/api/v1/staff", headers={"Authorization": f"Bearer {token}"}).status_code == 403
        assert client.get("/api/v1/audit-logs", headers={"Authorization": f"Bearer {token}"}).status_code == 403

    # Chief Doctor can create, update, and deactivate staff
    create_resp = client.post(
        "/api/v1/staff",
        headers={"Authorization": f"Bearer {chief_token}"},
        json={
            "full_name": "Alex Rivera, RN",
            "email": "alex.rn@cortexnova.local",
            "password": "StrongPassword123!",
            "role": "NURSE",
            "employee_id": "EMP-RN-099",
            "department": "Trauma ICU",
            "designation": "Trauma Nurse",
        },
    )
    assert create_resp.status_code == 201
    new_staff_id = create_resp.json()["id"]

    patch_resp = client.patch(
        f"/api/v1/staff/{new_staff_id}",
        headers={"Authorization": f"Bearer {chief_token}"},
        json={"designation": "Senior Trauma Nurse"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["staff_profile"]["designation"] == "Senior Trauma Nurse"

    del_resp = client.delete(
        f"/api/v1/staff/{new_staff_id}",
        headers={"Authorization": f"Bearer {chief_token}"},
    )
    assert del_resp.status_code == 200

    # Deactivated user cannot log in
    assert _login(client, "alex.rn@cortexnova.local", "StrongPassword123!").status_code == 403

    # Chief Doctor can view audit logs
    logs_resp = client.get("/api/v1/audit-logs", headers={"Authorization": f"Bearer {chief_token}"})
    assert logs_resp.status_code == 200
    assert logs_resp.json()["total"] >= 1


def test_public_register_doctor_and_reject_chief_doctor(client):
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dr. Samira Patel",
            "email": "samira@hospital.org",
            "password": "StrongPassword123!",
            "role": "DOCTOR",
            "department": "Emergency Medicine",
        },
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["user"]["role"] == "DOCTOR"
    assert "access_token" in reg_resp.json()

    # Duplicate email returns 409
    dup_resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dr. Samira Patel",
            "email": "samira@hospital.org",
            "password": "StrongPassword123!",
            "role": "DOCTOR",
            "department": "Emergency Medicine",
        },
    )
    assert dup_resp.status_code == 409

    # Cannot self-register as CHIEF_DOCTOR
    priv_esc = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Attacker",
            "email": "attacker@hospital.org",
            "password": "StrongPassword123!",
            "role": "CHIEF_DOCTOR",
            "department": "Emergency Medicine",
        },
    )
    assert priv_esc.status_code == 422
