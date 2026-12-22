"""add paramedic_requests and submitted_by columns

Revision ID: c1d2e3f4a5b6
Revises: b5bf28f28813
Create Date: 2026-12-23 01:05:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c1d2e3f4a5b6"
down_revision: Union[str, None] = "b5bf28f28813"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "paramedic_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hospital", sa.String(length=200), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=True),
        sa.Column("device_id", sa.String(length=160), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "APPROVED", "REJECTED", "REVOKED", name="paramedic_request_status"),
            nullable=False,
        ),
        sa.Column("claim_secret_hash", sa.String(length=128), nullable=False),
        sa.Column("access_token_hash", sa.String(length=128), nullable=True),
        sa.Column("token_claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_paramedic_requests_email"), "paramedic_requests", ["email"], unique=False)
    op.create_index(op.f("ix_paramedic_requests_hospital_id"), "paramedic_requests", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_paramedic_requests_device_id"), "paramedic_requests", ["device_id"], unique=False)
    op.create_index(op.f("ix_paramedic_requests_status"), "paramedic_requests", ["status"], unique=False)
    op.create_index(op.f("ix_paramedic_requests_access_token_hash"), "paramedic_requests", ["access_token_hash"], unique=True)

    op.add_column("clinical_records", sa.Column("submitted_by_id", sa.Uuid(), nullable=True))
    op.add_column("clinical_records", sa.Column("submitted_by_name", sa.String(length=150), nullable=True))
    op.add_column("clinical_records", sa.Column("submitted_by_email", sa.String(length=255), nullable=True))
    op.add_column("clinical_records", sa.Column("submitted_by_hospital", sa.String(length=200), nullable=True))
    op.create_index(op.f("ix_clinical_records_submitted_by_id"), "clinical_records", ["submitted_by_id"], unique=False)
    op.create_foreign_key(
        "fk_clinical_records_submitted_by_id",
        "clinical_records",
        "paramedic_requests",
        ["submitted_by_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_clinical_records_submitted_by_id", "clinical_records", type_="foreignkey")
    op.drop_index(op.f("ix_clinical_records_submitted_by_id"), table_name="clinical_records")
    op.drop_column("clinical_records", "submitted_by_hospital")
    op.drop_column("clinical_records", "submitted_by_email")
    op.drop_column("clinical_records", "submitted_by_name")
    op.drop_column("clinical_records", "submitted_by_id")

    op.drop_index(op.f("ix_paramedic_requests_access_token_hash"), table_name="paramedic_requests")
    op.drop_index(op.f("ix_paramedic_requests_status"), table_name="paramedic_requests")
    op.drop_index(op.f("ix_paramedic_requests_device_id"), table_name="paramedic_requests")
    op.drop_index(op.f("ix_paramedic_requests_hospital_id"), table_name="paramedic_requests")
    op.drop_index(op.f("ix_paramedic_requests_email"), table_name="paramedic_requests")
    op.drop_table("paramedic_requests")
