import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_client_ip, get_current_user, get_ingest_principal
from app.db.session import get_db
from app.models.audit import AuditAction, RecordAccessLog
from app.models.clinical_record import ClinicalRecord, Device, RecordAssignment, VerificationStatus
from app.models.paramedic_request import ParamedicRequest
from app.models.user import User, UserRole
from app.schemas.clinical_note import (
    ClinicalNoteIngest,
    ClinicalRecordDetail,
    ClinicalRecordSummary,
    IngestResponse,
    RecordListResponse,
    RecordStatsOut,
)
from app.services.ingestion import ingest_clinical_record
from app.services.pdf_generator import generate_clinical_record_pdf

router = APIRouter(prefix="/records", tags=["Clinical Records"])


def _to_summary(rec: ClinicalRecord) -> ClinicalRecordSummary:
    data = rec.clinical_data or {}
    incident = data.get("incident") or {}
    return ClinicalRecordSummary(
        id=rec.id,
        encounter_id=rec.encounter_id,
        root_encounter_id=rec.root_encounter_id,
        patient_reference=rec.patient_reference,
        title=data.get("title"),
        unit=data.get("unit"),
        clinician=data.get("clinician"),
        chief_complaint=data.get("chiefComplaint"),
        transport_priority=incident.get("transport_priority") if isinstance(incident, dict) else None,
        record_status=rec.record_status,
        verification_status=rec.verification_status.value,
        received_at=rec.received_at,
        encounter_timestamp=rec.encounter_timestamp,
        submitted_by_id=rec.submitted_by_id,
        submitted_by_name=rec.submitted_by_name,
        submitted_by_email=rec.submitted_by_email,
        submitted_by_hospital=rec.submitted_by_hospital,
    )


def _authorize_record_access(db: Session, user: User, record: ClinicalRecord) -> None:
    if user.staff_profile and record.hospital_id != user.staff_profile.assigned_hospital_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this hospital")
    if user.role == UserRole.CHIEF_DOCTOR:
        return
    if user.role == UserRole.DOCTOR:
        if user.staff_profile and record.department and record.department == user.staff_profile.department:
            return
        assigned = (
            db.query(RecordAssignment)
            .filter(RecordAssignment.clinical_record_id == record.id, RecordAssignment.user_id == user.id)
            .first()
        )
        if assigned is not None or (user.staff_profile and record.department is None):
            return
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Record not authorized for this doctor")
    if user.role == UserRole.NURSE:
        assigned = (
            db.query(RecordAssignment)
            .filter(RecordAssignment.clinical_record_id == record.id, RecordAssignment.user_id == user.id)
            .first()
        )
        same_dept = bool(
            user.staff_profile and record.department and record.department == user.staff_profile.department
        )
        if assigned is not None or same_dept:
            return
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Record not assigned to this nurse")


@router.post("/ingest", response_model=IngestResponse)
def ingest_record(
    request: Request,
    response: Response,
    raw_payload: dict[str, Any] = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: tuple[Device | None, ParamedicRequest | None] = Depends(get_ingest_principal),
    db: Session = Depends(get_db),
) -> IngestResponse:
    device, paramedic = principal
    try:
        validated = ClinicalNoteIngest.model_validate(raw_payload)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
        ) from exc
    result, is_new = ingest_clinical_record(
        db=db,
        device=device,
        paramedic=paramedic,
        raw_payload=raw_payload,
        validated=validated,
        idempotency_key=idempotency_key,
        ip_address=get_client_ip(request),
    )
    response.status_code = status.HTTP_201_CREATED if is_new else status.HTTP_200_OK
    return result


@router.get("", response_model=RecordListResponse)
def list_records(
    search: str | None = Query(default=None, max_length=120),
    record_status: str | None = Query(default=None),
    verification_status: VerificationStatus | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecordListResponse:
    base_query = db.query(ClinicalRecord)
    if current_user.staff_profile:
        base_query = base_query.filter(
            ClinicalRecord.hospital_id == current_user.staff_profile.assigned_hospital_id
        )
        if current_user.role in (UserRole.DOCTOR, UserRole.NURSE):
            assigned_ids = db.query(RecordAssignment.clinical_record_id).filter(
                RecordAssignment.user_id == current_user.id
            )
            base_query = base_query.filter(
                or_(
                    ClinicalRecord.department == current_user.staff_profile.department,
                    ClinicalRecord.id.in_(assigned_ids),
                )
            )

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    stats = RecordStatsOut(
        total_records=base_query.count(),
        today_records=base_query.filter(ClinicalRecord.received_at >= today_start).count(),
        verified_records=base_query.filter(
            ClinicalRecord.verification_status == VerificationStatus.VERIFIED
        ).count(),
        pending_review_records=base_query.filter(ClinicalRecord.record_status == "PENDING").count(),
    )

    filtered = base_query
    if search and search.strip():
        needle = f"%{search.strip()}%"
        filtered = filtered.filter(
            or_(
                ClinicalRecord.encounter_id.ilike(needle),
                ClinicalRecord.patient_reference.ilike(needle),
            )
        )
    if record_status and record_status.strip():
        filtered = filtered.filter(ClinicalRecord.record_status == record_status.strip().upper())
    if verification_status is not None:
        filtered = filtered.filter(ClinicalRecord.verification_status == verification_status)
    if date_from is not None:
        filtered = filtered.filter(ClinicalRecord.received_at >= date_from)
    if date_to is not None:
        filtered = filtered.filter(ClinicalRecord.received_at <= date_to)

    total = filtered.count()
    order_col = ClinicalRecord.received_at.asc() if sort_dir == "asc" else ClinicalRecord.received_at.desc()
    rows = filtered.order_by(order_col).offset(offset).limit(limit).all()

    return RecordListResponse(
        total=total,
        limit=limit,
        offset=offset,
        stats=stats,
        items=[_to_summary(r) for r in rows],
    )


@router.get("/{record_id}", response_model=ClinicalRecordDetail)
def get_record_detail(
    request: Request,
    record_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClinicalRecordDetail:
    record = db.query(ClinicalRecord).filter(ClinicalRecord.id == record_id).first()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinical record not found")

    _authorize_record_access(db, current_user, record)

    db.add(
        RecordAccessLog(
            user_id=current_user.id,
            clinical_record_id=record.id,
            action=AuditAction.VIEW,
            ip_address=get_client_ip(request),
            details={"encounter_id": record.encounter_id},
        )
    )
    db.commit()

    summary = _to_summary(record)
    return ClinicalRecordDetail(
        **summary.model_dump(),
        supersedes=record.supersedes,
        hospital_id=record.hospital_id,
        source_device_id=record.source_device_id,
        payload_hash=record.payload_hash,
        block_hash=record.block_hash,
        previous_hash=record.previous_hash,
        schema_version=record.schema_version,
        department=record.department,
        clinical_data=record.clinical_data,
    )


@router.get("/{record_id}/pdf")
def download_record_pdf(
    request: Request,
    record_id: uuid.UUID,
    inline: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    record = (
        db.query(ClinicalRecord)
        .options(joinedload(ClinicalRecord.hospital))
        .filter(ClinicalRecord.id == record_id)
        .first()
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinical record not found")

    _authorize_record_access(db, current_user, record)

    pdf_bytes = generate_clinical_record_pdf(record, record.hospital)

    db.add(
        RecordAccessLog(
            user_id=current_user.id,
            clinical_record_id=record.id,
            action=AuditAction.DOWNLOAD_PDF,
            ip_address=get_client_ip(request),
            details={"encounter_id": record.encounter_id},
        )
    )
    db.commit()

    safe_filename = f"cortex-nova-{record.encounter_id.replace('#', '_')}.pdf"
    disposition = "inline" if inline else "attachment"
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{safe_filename}"'},
    )
