import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { RefreshCw, Search } from 'lucide-react';
import { apiFetch } from '../api/client';
import { useConnectivity } from '../context/ConnectivityContext';
import type { RecordListResponse } from '../types/clinical';

function verificationBadgeClass(status: string): string {
  if (status === 'VERIFIED') return 'badge badge-success';
  if (status === 'PARTIAL_CHAIN') return 'badge badge-warning';
  if (status === 'MISMATCH') return 'badge badge-danger';
  return 'badge badge-neutral';
}

function reviewStatusBadgeClass(status: string): string {
  const upper = status.toUpperCase();
  if (upper === 'APPROVED' || upper === 'REVIEWED') return 'badge badge-success';
  if (upper === 'PENDING' || upper === 'EDITED') return 'badge badge-warning';
  if (upper === 'REJECTED') return 'badge badge-danger';
  return 'badge badge-neutral';
}

export function DashboardPage() {
  const { isOnline } = useConnectivity();
  const [data, setData] = useState<RecordListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [verificationFilter, setVerificationFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [sortDir, setSortDir] = useState<'desc' | 'asc'>('desc');
  const [page, setPage] = useState(0);
  const limit = 15;

  const fetchRecords = useCallback(async () => {
    if (!isOnline) {
      setError('Server is offline. Unable to refresh clinical records.');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        limit: String(limit),
        offset: String(page * limit),
        sort_dir: sortDir,
      });
      if (search.trim()) params.set('search', search.trim());
      if (statusFilter) params.set('record_status', statusFilter);
      if (verificationFilter) params.set('verification_status', verificationFilter);
      if (dateFrom) params.set('date_from', new Date(dateFrom).toISOString());

      const resp = await apiFetch<RecordListResponse>(`/records?${params.toString()}`);
      setData(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load clinical records');
    } finally {
      setLoading(false);
    }
  }, [isOnline, page, sortDir, search, statusFilter, verificationFilter, dateFrom]);

  useEffect(() => {
    void fetchRecords();
  }, [fetchRecords]);

  const totalPages = data ? Math.max(1, Math.ceil(data.total / limit)) : 1;

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 18 }}>
        <h1 style={{ margin: 0, fontSize: 22 }}>Incoming Clinical Records</h1>
        <button className="btn btn-outline" onClick={() => void fetchRecords()} disabled={!isOnline || loading}>
          <RefreshCw size={15} />
          Refresh
        </button>
      </div>

      {data && (
        <div className="stats-grid">
          <div className="card">
            <div className="stat-label">Total Records Received</div>
            <div className="stat-value">{data.stats.total_records}</div>
          </div>
          <div className="card">
            <div className="stat-label">Today&apos;s Incoming</div>
            <div className="stat-value">{data.stats.today_records}</div>
          </div>
          <div className="card">
            <div className="stat-label">SHA-256 v2 Verified</div>
            <div className="stat-value">{data.stats.verified_records}</div>
          </div>
          <div className="card">
            <div className="stat-label">Pending Review</div>
            <div className="stat-value">{data.stats.pending_review_records}</div>
          </div>
        </div>
      )}

      <div className="card" style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <div style={{ position: 'relative', flex: '1 1 240px' }}>
            <Search size={15} style={{ position: 'absolute', left: 10, top: 12, color: '#64748b' }} />
            <input
              className="input"
              style={{ width: '100%', paddingLeft: 32 }}
              placeholder="Search encounter ID or patient reference..."
              value={search}
              onChange={(e) => {
                setPage(0);
                setSearch(e.target.value);
              }}
            />
          </div>

          <select
            className="select"
            value={statusFilter}
            onChange={(e) => {
              setPage(0);
              setStatusFilter(e.target.value);
            }}
          >
            <option value="">All Review Statuses</option>
            <option value="PENDING">PENDING</option>
            <option value="APPROVED">APPROVED</option>
            <option value="EDITED">EDITED</option>
          </select>

          <select
            className="select"
            value={verificationFilter}
            onChange={(e) => {
              setPage(0);
              setVerificationFilter(e.target.value);
            }}
          >
            <option value="">All Verification</option>
            <option value="VERIFIED">VERIFIED</option>
            <option value="PARTIAL_CHAIN">PARTIAL_CHAIN</option>
            <option value="UNVERIFIED">UNVERIFIED</option>
            <option value="MISMATCH">MISMATCH</option>
          </select>

          <input
            type="date"
            className="input"
            value={dateFrom}
            onChange={(e) => {
              setPage(0);
              setDateFrom(e.target.value);
            }}
          />

          <button
            className="btn btn-outline"
            onClick={() => setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))}
          >
            Received: {sortDir === 'desc' ? 'Newest First' : 'Oldest First'}
          </button>
        </div>
      </div>

      {error && (
        <div className="card" style={{ borderColor: '#fca5a5', background: '#fef2f2', color: '#991b1b', marginBottom: 16 }}>
          {error}
        </div>
      )}

      <div className="card" style={{ padding: 0, overflowX: 'auto' }}>
        <table>
          <thead>
            <tr>
              <th>Encounter ID</th>
              <th>Patient Ref</th>
              <th>Summary / Chief Complaint</th>
              <th>Unit / Clinician</th>
              <th>Received At</th>
              <th>Verification</th>
              <th>Review Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && !data ? (
              <tr>
                <td colSpan={8} style={{ textAlign: 'center', padding: 32, color: '#64748b' }}>
                  Loading clinical records...
                </td>
              </tr>
            ) : data && data.items.length === 0 ? (
              <tr>
                <td colSpan={8} style={{ textAlign: 'center', padding: 32, color: '#64748b' }}>
                  No clinical records match your filters.
                </td>
              </tr>
            ) : (
              data?.items.map((item) => (
                <tr key={item.id}>
                  <td style={{ fontWeight: 600 }}>{item.encounter_id}</td>
                  <td>{item.patient_reference || 'Unspecified'}</td>
                  <td>
                    <div>{item.title || 'Clinical Handover'}</div>
                    {item.chief_complaint && (
                      <div style={{ fontSize: 12, color: '#64748b' }}>{item.chief_complaint}</div>
                    )}
                  </td>
                  <td>
                    <div>{item.unit || '—'}</div>
                    <div style={{ fontSize: 12, color: '#64748b' }}>{item.clinician || '—'}</div>
                  </td>
                  <td>{new Date(item.received_at).toLocaleString()}</td>
                  <td>
                    <span className={verificationBadgeClass(item.verification_status)}>
                      {item.verification_status}
                    </span>
                  </td>
                  <td>
                    <span className={reviewStatusBadgeClass(item.record_status)}>
                      {item.record_status}
                    </span>
                  </td>
                  <td>
                    <Link to={`/records/${item.id}`} className="btn btn-primary" style={{ padding: '6px 12px', fontSize: 12 }}>
                      View Details
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>

        {data && data.total > 0 && (
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, padding: '12px 16px' }}>
            <span style={{ fontSize: 13, color: '#64748b' }}>
              Page {page + 1} of {totalPages} ({data.total} records)
            </span>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-outline" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
                Previous
              </button>
              <button className="btn btn-outline" disabled={page + 1 >= totalPages} onClick={() => setPage((p) => p + 1)}>
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
