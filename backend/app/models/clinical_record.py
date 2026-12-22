import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class VerificationStatus(str, enum.Enum):
    VERIFIED = "VERIFIED"
    PARTIAL_CHAIN = "PARTIAL_CHAIN"
    UNVERIFIED = "UNVERIFIED"
    MISMATCH = "MISMATCH"


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    device_identifier: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    unit_call_sign: Mapped[str] = mapped_column(String(100), nullable=False)
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    hospital = relationship("Hospital", back_populates="devices")
    clinical_records = relationship("ClinicalRecord", back_populates="source_device")


class ClinicalRecord(Base):
    __tablename__ = "clinical_records"
    __table_args__ = (
        UniqueConstraint("hospital_id", "encounter_id", name="uq_hospital_encounter"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    encounter_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    root_encounter_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    supersedes: Mapped[str | None] = mapped_column(String(128), nullable=True)
    patient_reference: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    source_device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("devices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    encounter_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clinical_data: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=False)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    block_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, name="verification_status"),
        default=VerificationStatus.UNVERIFIED,
        nullable=False,
        index=True,
    )
    record_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    schema_version: Mapped[str] = mapped_column(String(16), default="v2", nullable=False)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    submitted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("paramedic_requests.id", ondelete="SET NULL"), nullable=True, index=True
    )
    submitted_by_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    submitted_by_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_by_hospital: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    hospital = relationship("Hospital", back_populates="clinical_records")
    source_device = relationship("Device", back_populates="clinical_records")
    assignments = relationship("RecordAssignment", back_populates="clinical_record", cascade="all, delete-orphan")


class RecordAssignment(Base):
    __tablename__ = "record_assignments"
    __table_args__ = (
        UniqueConstraint("clinical_record_id", "user_id", name="uq_record_user_assignment"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    clinical_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clinical_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    clinical_record = relationship("ClinicalRecord", back_populates="assignments")
