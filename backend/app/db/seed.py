import uuid
from sqlalchemy.orm import Session

from app.core.security import hash_password, sha256_token
from app.models.clinical_record import Device
from app.models.hospital import Hospital
from app.models.user import StaffProfile, User, UserRole


def seed_development_data(db: Session) -> dict[str, str]:
    """Idempotently seed a default hospital, staff accounts, and a sample Cortex Nova device for dev/testing."""
    hospital = db.query(Hospital).filter(Hospital.hospital_code == "CNH-MAIN").first()
    if hospital is None:
        hospital = Hospital(
            id=uuid.uuid4(),
            hospital_name="Cortex Nova General Hospital",
            hospital_code="CNH-MAIN",
            address="100 Medical Center Pkwy",
            contact_number="+1-555-0100",
        )
        db.add(hospital)
        db.flush()

    def ensure_user(
        *,
        email: str,
        full_name: str,
        role: UserRole,
        employee_id: str,
        password: str,
        department: str,
        designation: str,
        license_no: str | None,
    ) -> User:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            user = User(
                id=uuid.uuid4(),
                full_name=full_name,
                email=email,
                password_hash=hash_password(password),
                role=role,
                employee_id=employee_id,
                is_active=True,
            )
            db.add(user)
            db.flush()
            db.add(
                StaffProfile(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    assigned_hospital_id=hospital.id,
                    department=department,
                    designation=designation,
                    medical_license_number=license_no,
                )
            )
        return user

    ensure_user(
        email="admin",
        full_name="Dr. Elena Vance",
        role=UserRole.CHIEF_DOCTOR,
        employee_id="EMP-CHIEF-001",
        password="12345678",
        department="Emergency Medicine",
        designation="Chief Medical Officer",
        license_no="MD-90001",
    )
    ensure_user(
        email="doctor@cortexnova.local",
        full_name="Dr. Marcus Chen",
        role=UserRole.DOCTOR,
        employee_id="EMP-DOC-001",
        password="DoctorPassword123!",
        department="Emergency Medicine",
        designation="Attending Emergency Physician",
        license_no="MD-90042",
    )
    ensure_user(
        email="nurse@cortexnova.local",
        full_name="Sarah Jenkins, RN",
        role=UserRole.NURSE,
        employee_id="EMP-RN-001",
        password="NursePassword123!",
        department="Emergency Medicine",
        designation="Triage Charge Nurse",
        license_no="RN-44210",
    )

    raw_device_token = "cn-dev-medic1-token-change-in-prod"
    device = db.query(Device).filter(Device.device_identifier == "AMB-MEDIC-01").first()
    if device is None:
        device = Device(
            id=uuid.uuid4(),
            device_identifier="AMB-MEDIC-01",
            unit_call_sign="Medic 1",
            hospital_id=hospital.id,
            token_hash=sha256_token(raw_device_token),
            is_active=True,
        )
        db.add(device)

    db.commit()
    return {
        "hospital_code": hospital.hospital_code,
        "device_identifier": device.device_identifier,
        "dev_device_token": raw_device_token,
    }
