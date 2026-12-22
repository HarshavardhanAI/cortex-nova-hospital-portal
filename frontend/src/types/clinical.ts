export type UserRole = 'CHIEF_DOCTOR' | 'DOCTOR' | 'NURSE';

export interface StaffProfile {
  assigned_hospital_id: string;
  hospital_name?: string | null;
  department: string;
  designation: string;
  phone_number?: string | null;
  medical_license_number?: string | null;
}

export interface User {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  employee_id: string;
  is_active: boolean;
  last_login_at?: string | null;
  staff_profile?: StaffProfile | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  csrf_token: string;
  user: User;
}

export interface ClinicalRecordSummary {
  id: string;
  encounter_id: string;
  root_encounter_id: string;
  patient_reference?: string | null;
  title?: string | null;
  unit?: string | null;
  clinician?: string | null;
  chief_complaint?: string | null;
  transport_priority?: string | null;
  record_status: string;
  verification_status: 'VERIFIED' | 'PARTIAL_CHAIN' | 'UNVERIFIED' | 'MISMATCH';
  received_at: string;
  encounter_timestamp?: string | null;
  submitted_by_id?: string | null;
  submitted_by_name?: string | null;
  submitted_by_email?: string | null;
  submitted_by_hospital?: string | null;
}

export interface ParamedicRequestItem {
  request_id: string;
  name: string;
  email: string;
  hospital: string;
  device_id: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'REVOKED';
  token_claimed_at?: string | null;
  rejection_reason?: string | null;
  created_at: string;
  updated_at: string;
  reviewed_at?: string | null;
  reviewed_by?: string | null;
  last_seen_at?: string | null;
}

export interface ParamedicListResponse {
  pending_count: number;
  total: number;
  items: ParamedicRequestItem[];
}

export interface ClinicalNotePayload {
  resourceType: string;
  encounterId?: string;
  timestamp?: string;
  unit?: string;
  clinician?: string;
  title?: string;
  transcript?: string;
  reviewStatus?: string;
  amendmentNote?: string | null;
  patient?: {
    name?: string | null;
    patient_id?: string | null;
    dob?: string | null;
    age?: number | null;
    age_unit?: string | null;
    sex?: string | null;
    allergy_status?: string | null;
    pregnancy_status?: string | null;
  } | null;
  incident?: {
    incident_id?: string | null;
    location?: string | null;
    eta?: string | null;
    transport_priority?: string | null;
  } | null;
  chiefComplaint?: string | null;
  disposition?: string | null;
  entry?: Array<{
    resource: 'MedicationAdministration' | 'Procedure';
    drug?: string;
    name?: string;
    brandName?: string | null;
    dosage?: { value?: number | null; unit?: string; route?: string };
    status?: string;
    reason?: string | null;
    effectiveTime?: string;
    performedTime?: string;
    details?: string | null;
  }>;
  observations?: Array<{
    observation: string;
    status: string;
    time: string;
    sourceText?: string;
  }>;
  vitals?: Array<{
    label: string;
    value: string;
    unit: string;
    abnormal: boolean;
    severity?: string;
    time?: string | null;
  }>;
  alerts?: string[];
  allergiesStructured?: Array<{
    allergen: string;
    reaction?: string | null;
    severity: string;
  }>;
  allergyMedicationConflicts?: Array<{
    medication: string;
    allergen: string;
    severity: string;
  }>;
  historicalContext?: string[];
  handoverSummary?: {
    SAMPLE?: Record<string, unknown>;
    MIST?: Record<string, unknown>;
  } | null;
  warnings?: string[];
}

export interface ClinicalRecordDetail extends ClinicalRecordSummary {
  supersedes?: string | null;
  hospital_id: string;
  source_device_id?: string | null;
  payload_hash?: string | null;
  block_hash?: string | null;
  previous_hash?: string | null;
  schema_version: string;
  department?: string | null;
  clinical_data: ClinicalNotePayload;
}

export interface RecordStats {
  total_records: number;
  today_records: number;
  verified_records: number;
  pending_review_records: number;
}

export interface RecordListResponse {
  total: number;
  limit: number;
  offset: number;
  stats: RecordStats;
  items: ClinicalRecordSummary[];
}

export interface AuditLogItem {
  id: string;
  user_id?: string | null;
  user_name?: string | null;
  user_role?: string | null;
  clinical_record_id?: string | null;
  action: string;
  ip_address?: string | null;
  details?: Record<string, unknown> | null;
  timestamp: string;
}
