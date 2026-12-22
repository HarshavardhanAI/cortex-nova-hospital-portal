# Cortex Nova — Android API Contract (Passwordless Paramedic Auth & Record Ingest)

Base URL:
- Local Android Emulator: `http://10.0.2.2:8000/api/v1`
- Local USB/LAN: `http://<server-lan-ip>:8000/api/v1`
- Production: `https://<your-hospital-domain>/api/v1`

All endpoints accept and return `application/json`.

---

## 1. Submit Sign Up / Access Request (Public, Passwordless)

**`POST /paramedics/signup`**

Request body:
```json
{
  "name": "Alex Rivera",
  "email": "alex.rivera@ems.local",
  "hospital": "Cortex Nova General Hospital",
  "device_id": "android-pixel-01"
}
```
- `device_id` is optional (server generates one if omitted), but strongly recommended so resubmits from the same phone rotate `claim_secret` cleanly instead of creating duplicate pending rows.

Response **`201 Created`**:
```json
{
  "request_id": "<uuid>",
  "claim_secret": "<secret-shown-once>",
  "status": "PENDING",
  "message": "Request submitted. Waiting for hospital admin approval."
}
```

> **Security:** Store `request_id` and `claim_secret` securely on device (e.g., EncryptedSharedPreferences / Android Keystore) to poll for approval. Never log `claim_secret`.

---

## 2. Check Approval Status & Claim Bearer Token (Public, Secret-Protected)

**`POST /paramedics/status`**

Request body:
```json
{
  "request_id": "<uuid>",
  "claim_secret": "<secret-from-signup>"
}
```

Responses:
- **`401 Unauthorized`** — wrong `request_id` or `claim_secret`.
- **`200 OK` (`PENDING`)**:
  ```json
  {
    "status": "PENDING",
    "message": "Waiting for admin approval."
  }
  ```
- **`200 OK` (`REJECTED`)**:
  ```json
  {
    "status": "REJECTED",
    "rejection_reason": "Unverified badge number",
    "message": "Access request was rejected by the hospital admin."
  }
  ```
- **`200 OK` (`REVOKED`)**:
  ```json
  {
    "status": "REVOKED",
    "message": "Access has been revoked by the hospital admin."
  }
  ```
- **`200 OK` (`APPROVED` — first claim only)**:
  ```json
  {
    "status": "APPROVED",
    "access_token": "<secure-bearer-token>",
    "paramedic": {
      "id": "<uuid>",
      "name": "Alex Rivera",
      "email": "alex.rivera@ems.local",
      "hospital": "Cortex Nova General Hospital",
      "device_id": "android-pixel-01"
    }
  }
  ```
- **`200 OK` (`APPROVED` — subsequent polls after token already claimed)**:
  ```json
  {
    "status": "APPROVED",
    "token_already_claimed": true,
    "message": "Token was already claimed by this device.",
    "paramedic": { ... }
  }
  ```

> **Security:** Persist `access_token` securely for offline unlock. The server stores only its SHA-256 hash and will **never** return the raw token a second time.

---

## 3. Token Validation / Revocation Check (Authenticated)

**`GET /paramedics/me`**

Headers:
```
Authorization: Bearer <access_token>
```

Responses:
- **`200 OK`**:
  ```json
  {
    "status": "APPROVED",
    "paramedic": {
      "id": "<uuid>",
      "name": "Alex Rivera",
      "email": "alex.rivera@ems.local",
      "hospital": "Cortex Nova General Hospital",
      "device_id": "android-pixel-01"
    }
  }
  ```
- **`401 Unauthorized`** — token invalid or revoked. (If offline, keep the app unlocked using the locally stored token.)

---

## 4. Upload Clinical Record (Authenticated)

**`POST /records/ingest`**

Headers:
```
Authorization: Bearer <access_token>
Content-Type: application/json
Idempotency-Key: <optional-unique-key>
```

Body: existing Cortex Nova `ClinicalNote` JSON payload (`resourceType`, `encounterId`, `auditHash`, `patient`, `vitals`, `entry`, etc.).

Responses:
- **`201 Created`** — newly saved record.
- **`200 OK`** — idempotent duplicate replay (same `encounterId` + identical payload).
- **`401 Unauthorized` / `403 Forbidden`** — missing, pending, rejected, or revoked token.
- **`409 Conflict`** — same `encounterId` already exists with different content (submit an amendment `#vN` instead).
- **`422 Unprocessable Entity`** — payload schema validation error.

The server automatically attaches `submitted_by_id`, `submitted_by_name`, `submitted_by_email`, and `submitted_by_hospital` from the authenticated paramedic token and renders them in both the **Clinical Record** detail view and generated PDF report.

---

## 5. Admin-Protected Endpoints (Hospital Server Web UI)

Requires `CHIEF_DOCTOR` JWT (`Authorization: Bearer <admin_jwt>`):
- `POST /auth/login` — `{ "email": "...", "password": "..." }`
- `POST /auth/logout` — revoke refresh cookie
- `GET /auth/me` — current admin user
- `GET /paramedics/requests?status=PENDING|APPROVED|REJECTED|REVOKED` — list requests + `pending_count`
- `POST /paramedics/requests/{request_id}/accept` — `PENDING -> APPROVED`
- `POST /paramedics/requests/{request_id}/reject` — optional `{ "reason": "..." }`, `PENDING -> REJECTED`
- `POST /paramedics/requests/{request_id}/revoke` — `APPROVED -> REVOKED`, invalidates token immediately
