from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.audit import AuditAction, IdempotencyKey, RecordAccessLog
from app.models.clinical_record import ClinicalRecord, Device, VerificationStatus
from app.models.hospital import Hospital
from app.models.paramedic_request import ParamedicRequest
from app.schemas.clinical_note import ClinicalNoteIngest, IngestResponse
from app.services.hash_verifier import compute_sha256_json, verify_clinical_note_hashes


def _root_encounter_id(encounter_id: str) -> str:
    trimmed = encounter_id.strip()
    idx = trimmed.find("#")
    return trimmed[:idx] if idx >= 0 else trimmed


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        normalized = value.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _derive_patient_reference(note: ClinicalNoteIngest) -> str | None:
    if note.patient:
        if note.patient.patient_id:
            return note.patient.patient_id.strip()
        if note.patient.name:
            return note.patient.name.strip()
    return None


def ingest_clinical_record(
    *,
    db: Session,
    device: Device | None = None,
    paramedic: ParamedicRequest | None = None,
    raw_payload: dict[str, Any],
    validated: ClinicalNoteIngest,
    idempotency_key: str | None,
    ip_address: str | None,
) -> tuple[IngestResponse, bool]:
    """
    Validate, hash-verify, and store an incoming Cortex Nova ClinicalNote idempotently.
    Returns (IngestResponse, is_new_record).
    """
    effective_idem_key = (idempotency_key or "").strip() or validated.encounterId.strip()
    request_hash = compute_sha256_json(raw_payload)

    # Resolve hospital_id for the incoming record
    if device is not None:
        hospital_id = device.hospital_id
        actor_label = device.device_identifier
    elif paramedic is not None:
        if paramedic.hospital_id is not None:
            hospital_id = paramedic.hospital_id
        else:
            hosp = db.query(Hospital).first()
            if hosp is None:
                hosp = Hospital(hospital_name=paramedic.hospital, hospital_code="CNH-MAIN")
                db.add(hosp)
                db.flush()
            hospital_id = hosp.id
        actor_label = paramedic.email
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing ingest principal")

    if device is not None:
        existing_idem = (
            db.query(IdempotencyKey)
            .filter(
                IdempotencyKey.device_id == device.id,
                IdempotencyKey.idempotency_key == effective_idem_key,
            )
            .first()
        )
        if existing_idem is not None:
            if existing_idem.request_hash != request_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency-Key already used with a different clinical payload",
                )
            return IngestResponse(**existing_idem.response_body), False

    encounter_id = validated.encounterId.strip()
    existing_record = (
        db.query(ClinicalRecord)
        .filter(
            ClinicalRecord.hospital_id == hospital_id,
            ClinicalRecord.encounter_id == encounter_id,
        )
        .first()
    )
    if existing_record is not None:
        existing_hash = compute_sha256_json(existing_record.clinical_data)
        if existing_hash == request_hash:
            resp = IngestResponse(
                status="success",
                saved=True,
                message="Clinical record already ingested (idempotent replay)",
                record_id=str(existing_record.id),
                encounter_id=existing_record.encounter_id,
                encounterId=existing_record.encounter_id,
                verification_status=existing_record.verification_status.value,
                received_at=existing_record.received_at,
            )
            return resp, False
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Encounter '{encounter_id}' already exists with different content; submit an amendment (#vN) instead.",
        )

    # Check last synced block from this device for optional chain-continuity verification
    last_device_record = None
    if device is not None:
        last_device_record = (
            db.query(ClinicalRecord)
            .filter(
                ClinicalRecord.source_device_id == device.id,
                ClinicalRecord.block_hash.isnot(None),
            )
            .order_by(ClinicalRecord.received_at.desc())
            .first()
        )
    known_prev_hash = last_device_record.block_hash if last_device_record else None
    verification = verify_clinical_note_hashes(raw_payload, known_previous_block_hash=known_prev_hash)

    now = datetime.now(timezone.utc)
    clean_jsonb = dict(raw_payload)
    clean_jsonb.pop("pdfDocument", None)

    record = ClinicalRecord(
        id=uuid.uuid4(),
        encounter_id=encounter_id,
        root_encounter_id=_root_encounter_id(encounter_id),
        supersedes=validated.supersedes,
        patient_reference=_derive_patient_reference(validated),
        source_device_id=device.id if device is not None else None,
        hospital_id=hospital_id,
        received_at=now,
        encounter_timestamp=_parse_iso_datetime(validated.timestamp),
        clinical_data=clean_jsonb,
        payload_hash=validated.payloadHash,
        block_hash=validated.auditHash if validated.auditHash != "UNSEALED-OFFLINE" else None,
        previous_hash=validated.previousHash,
        verification_status=VerificationStatus(verification.status),
        record_status=validated.reviewStatus or "PENDING",
        schema_version="v2",
        department="Emergency Medicine",
        submitted_by_id=paramedic.id if paramedic is not None else None,
        submitted_by_name=paramedic.name if paramedic is not None else None,
        submitted_by_email=paramedic.email if paramedic is not None else None,
        submitted_by_hospital=paramedic.hospital if paramedic is not None else None,
    )
    db.add(record)
    db.flush()

    resp = IngestResponse(
        status="success",
        saved=True,
        message="Clinical record received successfully",
        record_id=str(record.id),
        encounter_id=record.encounter_id,
        encounterId=record.encounter_id,
        verification_status=record.verification_status.value,
        received_at=record.received_at,
    )

    if device is not None:
        db.add(
            IdempotencyKey(
                device_id=device.id,
                idempotency_key=effective_idem_key,
                request_hash=request_hash,
                clinical_record_id=record.id,
                response_body=resp.model_dump(mode="json"),
            )
        )
    db.add(
        RecordAccessLog(
            user_id=None,
            clinical_record_id=record.id,
            action=AuditAction.INGEST,
            ip_address=ip_address,
            details={
                "actor": actor_label,
                "submitted_by_name": paramedic.name if paramedic is not None else None,
                "verification_status": record.verification_status.value,
            },
        )
    )
    db.commit()
    return resp, True
