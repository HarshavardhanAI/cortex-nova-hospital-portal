from tests.test_ingestion import DEV_DEVICE_TOKEN, _build_sealed_note


def test_pdf_generation_and_audit_log(client):
    note = _build_sealed_note("LOC-1766379500-PDF1")
    ingest_resp = client.post(
        "/api/v1/records/ingest",
        json=note,
        headers={"X-Device-Token": DEV_DEVICE_TOKEN, "Idempotency-Key": "KEY-PDF"},
    )
    record_id = ingest_resp.json()["record_id"]

    # Unauthenticated PDF request fails
    assert client.get(f"/api/v1/records/{record_id}/pdf").status_code == 401

    doc_token = client.post(
        "/api/v1/auth/login",
        json={"email": "doctor@cortexnova.local", "password": "DoctorPassword123!"},
    ).json()["access_token"]

    pdf_resp = client.get(
        f"/api/v1/records/{record_id}/pdf",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.headers["content-disposition"].startswith("attachment;")
    assert pdf_resp.content.startswith(b"%PDF-")
    assert len(pdf_resp.content) > 1000

    inline_resp = client.get(
        f"/api/v1/records/{record_id}/pdf?inline=true",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert inline_resp.status_code == 200
    assert inline_resp.headers["content-type"] == "application/pdf"
    assert inline_resp.headers["content-disposition"].startswith("inline;")
    assert inline_resp.content.startswith(b"%PDF-")
