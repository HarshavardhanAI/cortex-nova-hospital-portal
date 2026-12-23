import { useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Download, Printer } from 'lucide-react';
import { apiFetch, downloadRecordPdfBlob } from '../api/client';
import { useConnectivity } from '../context/ConnectivityContext';
import type { ClinicalRecordDetail } from '../types/clinical';

function toTitleCase(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function UnknownBadge({ label = 'UNKNOWN' }: { label?: string }) {
  return (
    <span className="badge badge-neutral" style={{ opacity: 0.8, fontSize: 11 }}>
      {label}
    </span>
  );
}

function renderCellOrUnknown(value: string | null | undefined, label = 'UNKNOWN') {
  const trimmed = (value || '').trim();
  if (!trimmed || trimmed.toUpperCase() === 'UNSPECIFIED') {
    return <UnknownBadge label={label} />;
  }
  return trimmed;
}

export function RecordDetailPage() {
  const { recordId } = useParams<{ recordId: string }>();
  const { isOnline } = useConnectivity();
  const [record, setRecord] = useState<ClinicalRecordDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [printing, setPrinting] = useState(false);
  const printFrameRef = useRef<HTMLIFrameElement | null>(null);
  const printUrlRef = useRef<string | null>(null);

  useEffect(() => {
    return () => {
      if (printFrameRef.current) {
        printFrameRef.current.remove();
        printFrameRef.current = null;
      }
      if (printUrlRef.current) {
        URL.revokeObjectURL(printUrlRef.current);
        printUrlRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (!recordId) return;
    let active = true;
    setLoading(true);
    apiFetch<ClinicalRecordDetail>(`/records/${recordId}`)
      .then((res) => {
        if (active) setRecord(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Failed to load record');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [recordId]);

  const handleDownloadPdf = async () => {
    if (!record || !isOnline) return;
    setDownloading(true);
    try {
      const blob = await downloadRecordPdfBlob(record.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `cortex-nova-${record.encounter_id.replace('#', '_')}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to download PDF');
    } finally {
      setDownloading(false);
    }
  };

  const handlePrintView = async () => {
    if (!record || !isOnline) return;
    const isMobileViewer =
      typeof navigator !== 'undefined' &&
      /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
    const popup = isMobileViewer ? window.open('', '_blank') : null;

    setPrinting(true);
    setError(null);
    try {
      const blob = await downloadRecordPdfBlob(record.id, true);
      if (printFrameRef.current) {
        printFrameRef.current.remove();
        printFrameRef.current = null;
      }
      if (printUrlRef.current) {
        URL.revokeObjectURL(printUrlRef.current);
      }
      const url = URL.createObjectURL(blob);
      printUrlRef.current = url;

      if (popup) {
        popup.location.href = url;
        return;
      }

      const iframe = document.createElement('iframe');
      iframe.style.position = 'fixed';
      iframe.style.right = '0';
      iframe.style.bottom = '0';
      iframe.style.width = '0';
      iframe.style.height = '0';
      iframe.style.border = '0';
      iframe.style.visibility = 'hidden';
      iframe.title = 'Clinical Record Print View';
      iframe.onload = () => {
        window.setTimeout(() => {
          try {
            iframe.contentWindow?.focus();
            iframe.contentWindow?.print();
          } catch {
            window.open(url, '_blank', 'noopener,noreferrer');
          }
        }, 150);
      };
      iframe.src = url;
      printFrameRef.current = iframe;
      document.body.appendChild(iframe);
    } catch (err) {
      if (popup) popup.close();
      setError(err instanceof Error ? err.message : 'Failed to open print view');
    } finally {
      setPrinting(false);
    }
  };

  if (loading) return <div className="card">Loading clinical record...</div>;
  if (error) return <div className="card" style={{ color: '#991b1b' }}>{error}</div>;
  if (!record) return <div className="card">Record not found.</div>;

  const data = record.clinical_data;
  const meds = (data.entry || []).filter((e) => e.resource === 'MedicationAdministration');
  const procs = (data.entry || []).filter((e) => e.resource === 'Procedure');

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="no-print" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <Link to="/" className="btn btn-outline">
          <ArrowLeft size={15} /> Back to Records
        </Link>
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="btn btn-outline" disabled={!isOnline || printing} onClick={() => void handlePrintView()}>
            <Printer size={15} /> {printing ? 'Preparing Print...' : 'Print View'}
          </button>
          <button className="btn btn-primary" disabled={!isOnline || downloading} onClick={() => void handleDownloadPdf()}>
            <Download size={15} /> {downloading ? 'Generating PDF...' : 'Generate PDF'}
          </button>
        </div>
      </div>

      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <h1 style={{ margin: 0, fontSize: 21 }}>{data.title || record.encounter_id}</h1>
            <div style={{ fontSize: 13, color: '#64748b', marginTop: 4 }}>
              Encounter: <strong>{record.encounter_id}</strong> · Unit: {data.unit || 'N/A'} · Clinician: {data.clinician || 'N/A'}
            </div>
            {(record.submitted_by_name || record.submitted_by_hospital) && (
              <div style={{ fontSize: 13, color: '#0f3d5e', marginTop: 4 }}>
                Submitted by: <strong>{record.submitted_by_name || 'N/A'}</strong>
                {record.submitted_by_email ? ` (${record.submitted_by_email})` : ''} · Hospital: {record.submitted_by_hospital || 'N/A'}
              </div>
            )}
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <span className={`badge ${record.verification_status === 'VERIFIED' ? 'badge-success' : record.verification_status === 'MISMATCH' ? 'badge-danger' : 'badge-warning'}`}>
              {record.verification_status}
            </span>
            <span className="badge badge-neutral">{record.record_status}</span>
          </div>
        </div>
      </div>

      {(data.alerts?.length || data.allergyMedicationConflicts?.length) ? (
        <div className="card" style={{ borderColor: '#fca5a5', background: '#fef2f2' }}>
          <h2 style={{ margin: '0 0 8px', fontSize: 16, color: '#991b1b' }}>Emergency Alerts & Safety Warnings</h2>
          <ul style={{ margin: 0, paddingLeft: 20, color: '#7f1d1d' }}>
            {data.alerts?.map((a, i) => <li key={`a-${i}`}>{a}</li>)}
            {data.allergyMedicationConflicts?.map((c, i) => (
              <li key={`c-${i}`}>
                <strong>{c.severity} ALLERGY CONFLICT:</strong> {c.medication} vs {c.allergen}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {data.patient && (
        <div className="card">
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Patient Information</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12, fontSize: 14 }}>
            {data.patient.name && <div><strong>Name:</strong> {data.patient.name}</div>}
            {data.patient.patient_id && <div><strong>Patient ID:</strong> {data.patient.patient_id}</div>}
            {data.patient.age != null && <div><strong>Age:</strong> {data.patient.age} {data.patient.age_unit || ''}</div>}
            {data.patient.sex && <div><strong>Sex:</strong> {toTitleCase(data.patient.sex)}</div>}
            {data.patient.allergy_status && <div><strong>Allergy Status:</strong> {data.patient.allergy_status}</div>}
            {data.chiefComplaint && <div><strong>Chief Complaint:</strong> {data.chiefComplaint}</div>}
            {data.disposition && <div><strong>Disposition:</strong> {data.disposition}</div>}
          </div>
        </div>
      )}

      {data.vitals && data.vitals.length > 0 && (
        <div className="card" style={{ overflowX: 'auto' }}>
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Vital Signs</h2>
          <table>
            <thead>
              <tr><th>Vital</th><th>Value</th><th>Unit</th><th>Severity</th><th>Time</th></tr>
            </thead>
            <tbody>
              {data.vitals.map((v, i) => (
                <tr key={i}>
                  <td>{v.label}</td>
                  <td style={{ fontWeight: 600 }}>{v.value}</td>
                  <td>{v.unit}</td>
                  <td>
                    <span className={`badge ${v.abnormal ? 'badge-danger' : 'badge-success'}`}>
                      {v.severity || (v.abnormal ? 'ABNORMAL' : 'NORMAL')}
                    </span>
                  </td>
                  <td>{renderCellOrUnknown(v.time)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data.allergiesStructured && data.allergiesStructured.length > 0 && (
        <div className="card" style={{ overflowX: 'auto' }}>
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Allergies</h2>
          <table>
            <thead><tr><th>Allergen</th><th>Reaction</th><th>Severity</th></tr></thead>
            <tbody>
              {data.allergiesStructured.map((al, i) => (
                <tr key={i}>
                  <td style={{ fontWeight: 600 }}>{al.allergen}</td>
                  <td>{renderCellOrUnknown(al.reaction, 'NOT STATED')}</td>
                  <td><span className="badge badge-danger">{al.severity}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {meds.length > 0 && (
        <div className="card" style={{ overflowX: 'auto' }}>
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Medications</h2>
          <table>
            <thead><tr><th>Drug</th><th>Dose / Route</th><th>Status</th><th>Effective Time</th></tr></thead>
            <tbody>
              {meds.map((m, i) => (
                <tr key={i}>
                  <td style={{ fontWeight: 600 }}>{m.drug}</td>
                  <td>
                    {m.dosage?.value != null ? (
                      `${m.dosage.value} ${m.dosage.unit || ''}`.trim()
                    ) : (
                      <UnknownBadge label="NOT STATED" />
                    )}{' '}
                    /{' '}
                    {renderCellOrUnknown(m.dosage?.route)}
                  </td>
                  <td>{renderCellOrUnknown(m.status)}</td>
                  <td>{renderCellOrUnknown(m.effectiveTime)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {procs.length > 0 && (
        <div className="card" style={{ overflowX: 'auto' }}>
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Procedures</h2>
          <table>
            <thead><tr><th>Procedure</th><th>Status</th><th>Details</th><th>Time</th></tr></thead>
            <tbody>
              {procs.map((p, i) => (
                <tr key={i}>
                  <td style={{ fontWeight: 600 }}>{p.name}</td>
                  <td>{renderCellOrUnknown(p.status)}</td>
                  <td>{renderCellOrUnknown(p.details, 'NOT STATED')}</td>
                  <td>{renderCellOrUnknown(p.performedTime)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data.observations && data.observations.length > 0 && (
        <div className="card" style={{ overflowX: 'auto' }}>
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Clinical Observations</h2>
          <table>
            <thead><tr><th>Observation</th><th>Status</th><th>Time</th><th>Source</th></tr></thead>
            <tbody>
              {data.observations.map((o, i) => (
                <tr key={i}>
                  <td>{o.observation}</td>
                  <td>{renderCellOrUnknown(o.status)}</td>
                  <td>{renderCellOrUnknown(o.time)}</td>
                  <td>{renderCellOrUnknown(o.sourceText, 'NOT STATED')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data.historicalContext && data.historicalContext.length > 0 && (
        <div className="card">
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Medical History</h2>
          <ul style={{ margin: 0, paddingLeft: 20 }}>
            {data.historicalContext.map((h, i) => <li key={i}>{h}</li>)}
          </ul>
        </div>
      )}

      {data.transcript && (
        <div className="card">
          <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Original Transcript</h2>
          <p style={{ margin: 0, whiteSpace: 'pre-wrap', fontSize: 14 }}>{data.transcript}</p>
        </div>
      )}

      <div className="card">
        <h2 style={{ margin: '0 0 10px', fontSize: 16 }}>Audit & Hash-Chain Verification</h2>
        <div style={{ fontSize: 12, fontFamily: 'monospace', color: '#475569', wordBreak: 'break-all' }}>
          <div><strong>Schema Version:</strong> {record.schema_version}</div>
          <div><strong>Payload Hash:</strong> {record.payload_hash || 'N/A'}</div>
          <div><strong>Block Hash (v2):</strong> {record.block_hash || 'N/A'}</div>
          <div><strong>Previous Hash:</strong> {record.previous_hash || 'N/A'}</div>
          <div><strong>Received At:</strong> {new Date(record.received_at).toISOString()}</div>
        </div>
      </div>
    </div>
  );
}
