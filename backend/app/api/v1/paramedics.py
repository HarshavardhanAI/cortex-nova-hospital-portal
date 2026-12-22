import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_paramedic, require_roles
from app.core.config import get_settings
from app.core.security import constant_time_equals, generate_opaque_token, sha256_token
from app.db.session import get_db
from app.models.audit import AuditAction, RecordAccessLog
from app.models.hospital import Hospital
from app.models.paramedic_request import ParamedicRequest, ParamedicRequestStatus
from app.models.user import User, UserRole
from app.schemas.paramedic import (
    ParamedicInfoOut,
    ParamedicListResponse,
    ParamedicMeResponse,
    ParamedicRequestOut,
    ParamedicSignupRequest,
    ParamedicSignupResponse,
    ParamedicStatusRequest,
    ParamedicStatusResponse,
    RejectRequestBody,
)

router = APIRouter(prefix="/paramedics", tags=["Paramedic Onboarding"])
limiter = Limiter(key_func=get_remote_address)


def _to_info(req: ParamedicRequest) -> ParamedicInfoOut:
    return ParamedicInfoOut(
        id=str(req.id),
        name=req.name,
        email=req.email,
        hospital=req.hospital,
        device_id=req.device_id,
    )


def _to_out(req: ParamedicRequest) -> ParamedicRequestOut:
    return ParamedicRequestOut(
        request_id=str(req.id),
        name=req.name,
        email=req.email,
        hospital=req.hospital,
        device_id=req.device_id,
        status=req.status.value,
        token_claimed_at=req.token_claimed_at,
        rejection_reason=req.rejection_reason,
        created_at=req.created_at,
        updated_at=req.updated_at,
        reviewed_at=req.reviewed_at,
        reviewed_by=str(req.reviewed_by) if req.reviewed_by else None,
        last_seen_at=req.last_seen_at,
    )


@router.post("/signup", response_model=ParamedicSignupResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(lambda: get_settings().login_rate_limit)
def paramedic_signup(
    request: Request,
    payload: ParamedicSignupRequest,
    db: Session = Depends(get_db),
) -> ParamedicSignupResponse:
    name = payload.name.strip()
    email = payload.email.strip().lower()
    hospital_name = payload.hospital.strip()
    device_id = (payload.device_id or "").strip() or f"device-{uuid.uuid4().hex[:12]}"

    claim_secret = generate_opaque_token(32)
    claim_hash = sha256_token(claim_secret)
    now = datetime.now(timezone.utc)

    # Check if an active PENDING request exists for the same email + device_id
    existing_pending = (
        db.query(ParamedicRequest)
        .filter(
            ParamedicRequest.email == email,
            ParamedicRequest.device_id == device_id,
            ParamedicRequest.status == ParamedicRequestStatus.PENDING,
        )
        .first()
    )
    if existing_pending is not None:
        existing_pending.name = name
        existing_pending.hospital = hospital_name
        existing_pending.claim_secret_hash = claim_hash
        existing_pending.updated_at = now
        db.commit()
        return ParamedicSignupResponse(
            request_id=str(existing_pending.id),
            claim_secret=claim_secret,
            status=ParamedicRequestStatus.PENDING.value,
            message="Request submitted. Waiting for hospital admin approval.",
        )

    # Resolve matching hospital if present, otherwise default to first hospital on accept
    matched_hospital = (
        db.query(Hospital)
        .filter(Hospital.hospital_name.ilike(hospital_name))
        .first()
    )

    new_req = ParamedicRequest(
        id=uuid.uuid4(),
        name=name,
        email=email,
        hospital=hospital_name,
        hospital_id=matched_hospital.id if matched_hospital else None,
        device_id=device_id,
        status=ParamedicRequestStatus.PENDING,
        claim_secret_hash=claim_hash,
        created_at=now,
        updated_at=now,
    )
    db.add(new_req)
    db.commit()

    return ParamedicSignupResponse(
        request_id=str(new_req.id),
        claim_secret=claim_secret,
        status=ParamedicRequestStatus.PENDING.value,
        message="Request submitted. Waiting for hospital admin approval.",
    )


@router.post("/status", response_model=ParamedicStatusResponse)
@limiter.limit(lambda: get_settings().login_rate_limit)
def check_approval_status(
    request: Request,
    payload: ParamedicStatusRequest,
    db: Session = Depends(get_db),
) -> ParamedicStatusResponse:
    req = db.query(ParamedicRequest).filter(ParamedicRequest.id == payload.request_id).first()
    if req is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid request credentials")

    provided_hash = sha256_token(payload.claim_secret)
    if not constant_time_equals(provided_hash, req.claim_secret_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid request credentials")

    req.last_seen_at = datetime.now(timezone.utc)

    if req.status == ParamedicRequestStatus.PENDING:
        db.commit()
        return ParamedicStatusResponse(
            status=req.status.value,
            message="Waiting for admin approval.",
        )

    if req.status == ParamedicRequestStatus.REJECTED:
        db.commit()
        return ParamedicStatusResponse(
            status=req.status.value,
            rejection_reason=req.rejection_reason,
            message="Access request was rejected by the hospital admin.",
        )

    if req.status == ParamedicRequestStatus.REVOKED:
        db.commit()
        return ParamedicStatusResponse(
            status=req.status.value,
            message="Access has been revoked by the hospital admin.",
        )

    # APPROVED
    if req.token_claimed_at is None:
        raw_token = generate_opaque_token(32)
        now = datetime.now(timezone.utc)
        req.access_token_hash = sha256_token(raw_token)
        req.token_claimed_at = now
        db.commit()
        return ParamedicStatusResponse(
            status=req.status.value,
            access_token=raw_token,
            paramedic=_to_info(req),
        )

    db.commit()
    return ParamedicStatusResponse(
        status=req.status.value,
        token_already_claimed=True,
        message="Token was already claimed by this device.",
        paramedic=_to_info(req),
    )


@router.get("/me", response_model=ParamedicMeResponse)
def get_paramedic_me(
    paramedic: ParamedicRequest = Depends(get_current_paramedic),
) -> ParamedicMeResponse:
    return ParamedicMeResponse(
        status=paramedic.status.value,
        paramedic=_to_info(paramedic),
    )


@router.get("/requests", response_model=ParamedicListResponse)
def list_paramedic_requests(
    status_filter: ParamedicRequestStatus | None = Query(default=None, alias="status"),
    _admin: User = Depends(require_roles(UserRole.CHIEF_DOCTOR)),
    db: Session = Depends(get_db),
) -> ParamedicListResponse:
    pending_count = (
        db.query(ParamedicRequest)
        .filter(ParamedicRequest.status == ParamedicRequestStatus.PENDING)
        .count()
    )
    query = db.query(ParamedicRequest)
    if status_filter is not None:
        query = query.filter(ParamedicRequest.status == status_filter)
    rows = query.order_by(ParamedicRequest.created_at.desc()).all()
    return ParamedicListResponse(
        pending_count=pending_count,
        total=len(rows),
        items=[_to_out(r) for r in rows],
    )


@router.post("/requests/{request_id}/accept", response_model=ParamedicRequestOut)
def accept_paramedic_request(
    request: Request,
    request_id: uuid.UUID,
    admin: User = Depends(require_roles(UserRole.CHIEF_DOCTOR)),
    db: Session = Depends(get_db),
) -> ParamedicRequestOut:
    req = db.query(ParamedicRequest).filter(ParamedicRequest.id == request_id).first()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paramedic request not found")
    if req.status != ParamedicRequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot accept a request with status {req.status.value}",
        )

    now = datetime.now(timezone.utc)
    if req.hospital_id is None and admin.staff_profile is not None:
        req.hospital_id = admin.staff_profile.assigned_hospital_id

    req.status = ParamedicRequestStatus.APPROVED
    req.token_claimed_at = None
    req.access_token_hash = None
    req.rejection_reason = None
    req.reviewed_at = now
    req.reviewed_by = admin.id
    req.updated_at = now

    db.add(
        RecordAccessLog(
            user_id=admin.id,
            action=AuditAction.STAFF_UPDATE,
            ip_address=get_client_ip(request),
            details={"operation": "accept_paramedic", "request_id": str(req.id), "email": req.email},
        )
    )
    db.commit()
    db.refresh(req)
    return _to_out(req)


@router.post("/requests/{request_id}/reject", response_model=ParamedicRequestOut)
def reject_paramedic_request(
    request: Request,
    request_id: uuid.UUID,
    payload: RejectRequestBody | None = None,
    admin: User = Depends(require_roles(UserRole.CHIEF_DOCTOR)),
    db: Session = Depends(get_db),
) -> ParamedicRequestOut:
    req = db.query(ParamedicRequest).filter(ParamedicRequest.id == request_id).first()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paramedic request not found")
    if req.status != ParamedicRequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reject a request with status {req.status.value}",
        )

    now = datetime.now(timezone.utc)
    req.status = ParamedicRequestStatus.REJECTED
    req.access_token_hash = None
    req.token_claimed_at = None
    req.rejection_reason = payload.reason.strip() if payload and payload.reason else None
    req.reviewed_at = now
    req.reviewed_by = admin.id
    req.updated_at = now

    db.add(
        RecordAccessLog(
            user_id=admin.id,
            action=AuditAction.STAFF_UPDATE,
            ip_address=get_client_ip(request),
            details={"operation": "reject_paramedic", "request_id": str(req.id), "email": req.email},
        )
    )
    db.commit()
    db.refresh(req)
    return _to_out(req)


@router.post("/requests/{request_id}/revoke", response_model=ParamedicRequestOut)
def revoke_paramedic_access(
    request: Request,
    request_id: uuid.UUID,
    admin: User = Depends(require_roles(UserRole.CHIEF_DOCTOR)),
    db: Session = Depends(get_db),
) -> ParamedicRequestOut:
    req = db.query(ParamedicRequest).filter(ParamedicRequest.id == request_id).first()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paramedic request not found")
    if req.status != ParamedicRequestStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot revoke a request with status {req.status.value}",
        )

    now = datetime.now(timezone.utc)
    req.status = ParamedicRequestStatus.REVOKED
    req.access_token_hash = None
    req.reviewed_at = now
    req.reviewed_by = admin.id
    req.updated_at = now

    db.add(
        RecordAccessLog(
            user_id=admin.id,
            action=AuditAction.STAFF_UPDATE,
            ip_address=get_client_ip(request),
            details={"operation": "revoke_paramedic", "request_id": str(req.id), "email": req.email},
        )
    )
    db.commit()
    db.refresh(req)
    return _to_out(req)
