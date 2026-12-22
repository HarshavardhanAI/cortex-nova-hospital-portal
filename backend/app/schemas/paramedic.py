from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class ParamedicSignupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    email: str = Field(..., min_length=3, max_length=255)
    hospital: str = Field(..., min_length=1, max_length=200)
    device_id: str | None = Field(default=None, max_length=160)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        s = v.strip().lower()
        if "@" not in s or "." not in s.split("@")[-1]:
            raise ValueError("Invalid email address")
        return s


class ParamedicSignupResponse(BaseModel):
    request_id: str
    claim_secret: str
    status: str = "PENDING"
    message: str = "Request submitted. Waiting for hospital admin approval."


class ParamedicStatusRequest(BaseModel):
    request_id: uuid.UUID
    claim_secret: str = Field(..., min_length=1)


class ParamedicInfoOut(BaseModel):
    id: str
    name: str
    email: str
    hospital: str
    device_id: str


class ParamedicStatusResponse(BaseModel):
    status: str
    message: str | None = None
    access_token: str | None = None
    token_already_claimed: bool | None = None
    rejection_reason: str | None = None
    paramedic: ParamedicInfoOut | None = None


class ParamedicMeResponse(BaseModel):
    status: str
    paramedic: ParamedicInfoOut


class ParamedicRequestOut(BaseModel):
    request_id: str
    name: str
    email: str
    hospital: str
    device_id: str
    status: str
    token_claimed_at: datetime | None = None
    rejection_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None
    last_seen_at: datetime | None = None


class ParamedicListResponse(BaseModel):
    pending_count: int
    total: int
    items: list[ParamedicRequestOut]


class RejectRequestBody(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
