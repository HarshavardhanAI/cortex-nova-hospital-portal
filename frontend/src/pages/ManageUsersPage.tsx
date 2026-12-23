import { useCallback, useEffect, useState } from 'react';
import { Check, RefreshCw, ShieldAlert, X } from 'lucide-react';
import { apiFetch } from '../api/client';
import { useConnectivity } from '../context/ConnectivityContext';
import type { ParamedicListResponse, ParamedicRequestItem } from '../types/clinical';

type Tab = 'APPROVED' | 'REJECTED' | 'REVOKED';

export function ManageUsersPage() {
  const { isOnline } = useConnectivity();
  const [data, setData] = useState<ParamedicListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});
  const [activeTab, setActiveTab] = useState<Tab>('APPROVED');

  const loadRequests = useCallback(async (silent = false) => {
    if (!isOnline) return;
    if (!silent) setLoading(true);
    try {
      const resp = await apiFetch<ParamedicListResponse>('/paramedics/requests');
      setData(resp);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load paramedic requests');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [isOnline]);

  useEffect(() => {
    void loadRequests(false);
    const interval = window.setInterval(() => {
      void loadRequests(true);
    }, 8000);
    return () => window.clearInterval(interval);
  }, [loadRequests]);

  const handleAccept = async (item: ParamedicRequestItem) => {
    setBusyId(item.request_id);
    setNotice(null);
    setError(null);
    try {
      await apiFetch<ParamedicRequestItem>(`/paramedics/requests/${item.request_id}/accept`, {
        method: 'POST',
      });
      setNotice(`Approved ${item.name} (${item.email}). Their device can now claim its secure token.`);
      await loadRequests(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to accept request');
    } finally {
      setBusyId(null);
    }
  };

  const handleReject = async (item: ParamedicRequestItem) => {
    setBusyId(item.request_id);
    setNotice(null);
    setError(null);
    try {
      const reason = (rejectReasons[item.request_id] || '').trim() || undefined;
      await apiFetch<ParamedicRequestItem>(`/paramedics/requests/${item.request_id}/reject`, {
        method: 'POST',
        body: JSON.stringify({ reason }),
      });
      setNotice(`Rejected ${item.name} (${item.email}).`);
      setRejectReasons((prev) => {
        const next = { ...prev };
        delete next[item.request_id];
        return next;
      });
      await loadRequests(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reject request');
    } finally {
      setBusyId(null);
    }
  };

  const handleRevoke = async (item: ParamedicRequestItem) => {
    setBusyId(item.request_id);
    setNotice(null);
    setError(null);
    try {
      await apiFetch<ParamedicRequestItem>(`/paramedics/requests/${item.request_id}/revoke`, {
        method: 'POST',
      });
      setNotice(`Revoked access for ${item.name}. Token is invalidated immediately.`);
      await loadRequests(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to revoke access');
    } finally {
      setBusyId(null);
    }
  };

  const pendingItems = (data?.items || []).filter((i) => i.status === 'PENDING');
  const tabItems = (data?.items || []).filter((i) => i.status === activeTab);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22 }}>Manage Users</h1>
          <div style={{ fontSize: 13, color: '#64748b', marginTop: 2 }}>
            Review passwordless paramedic access requests and manage active device tokens
          </div>
        </div>
        <button className="btn btn-outline" disabled={!isOnline || loading} onClick={() => void loadRequests(false)}>
          <RefreshCw size={15} /> Refresh
        </button>
      </div>

      {error && (
        <div className="card" style={{ borderColor: '#fca5a5', background: '#fef2f2', color: '#991b1b' }}>
          {error}
        </div>
      )}
      {notice && (
        <div className="card" style={{ borderColor: '#86efac', background: '#f0fdf4', color: '#166534' }}>
          {notice}
        </div>
      )}

      {/* New Request Section */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '14px 18px',
            borderBottom: '1px solid #e2e8f0',
            background: '#f8fafc',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <h2 style={{ margin: 0, fontSize: 16 }}>New Request</h2>
            <span className={`badge ${pendingItems.length > 0 ? 'badge-warning' : 'badge-neutral'}`}>
              {pendingItems.length} Pending
            </span>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table>
            <thead>
              <tr>
                <th>Paramedic Name</th>
                <th>Email</th>
                <th>Hospital</th>
                <th>Requested At</th>
                <th>Rejection Reason (optional)</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {loading && !data ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', padding: 24, color: '#64748b' }}>
                    Loading requests...
                  </td>
                </tr>
              ) : pendingItems.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', padding: 24, color: '#64748b' }}>
                    No pending paramedic requests.
                  </td>
                </tr>
              ) : (
                pendingItems.map((item) => {
                  const isBusy = busyId === item.request_id;
                  return (
                    <tr key={item.request_id}>
                      <td style={{ fontWeight: 600 }}>{item.name}</td>
                      <td>{item.email}</td>
                      <td>{item.hospital}</td>
                      <td style={{ fontSize: 13, color: '#475569' }}>
                        {new Date(item.created_at).toLocaleString()}
                      </td>
                      <td>
                        <input
                          className="input"
                          style={{ width: '100%', minWidth: 160, padding: '6px 8px', fontSize: 12 }}
                          placeholder="Optional reason..."
                          value={rejectReasons[item.request_id] || ''}
                          onChange={(e) =>
                            setRejectReasons((prev) => ({
                              ...prev,
                              [item.request_id]: e.target.value,
                            }))
                          }
                        />
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: 8 }}>
                          <button
                            className="btn btn-danger"
                            style={{ padding: '6px 12px', fontSize: 12 }}
                            disabled={isBusy || !isOnline}
                            title="Reject request"
                            onClick={() => void handleReject(item)}
                          >
                            <X size={14} /> Reject
                          </button>
                          <button
                            className="btn btn-primary"
                            style={{ padding: '6px 12px', fontSize: 12, background: '#15803d', borderColor: '#15803d' }}
                            disabled={isBusy || !isOnline}
                            title="Accept request"
                            onClick={() => void handleAccept(item)}
                          >
                            <Check size={14} /> Accept
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Approved / Rejected / Revoked Tabs */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: 8,
            padding: '12px 18px',
            borderBottom: '1px solid #e2e8f0',
            background: '#f8fafc',
          }}
        >
          {(['APPROVED', 'REJECTED', 'REVOKED'] as Tab[]).map((tab) => {
            const count = (data?.items || []).filter((i) => i.status === tab).length;
            return (
              <button
                key={tab}
                type="button"
                className={`btn ${activeTab === tab ? 'btn-primary' : 'btn-outline'}`}
                style={{ padding: '6px 12px', fontSize: 13 }}
                onClick={() => setActiveTab(tab)}
              >
                {tab.charAt(0) + tab.slice(1).toLowerCase()} ({count})
              </button>
            );
          })}
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table>
            <thead>
              <tr>
                <th>Paramedic Name</th>
                <th>Email</th>
                <th>Hospital</th>
                <th>Device ID</th>
                <th>Updated / Reviewed</th>
                <th>Details / Action</th>
              </tr>
            </thead>
            <tbody>
              {tabItems.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', padding: 24, color: '#64748b' }}>
                    No {activeTab.toLowerCase()} accounts.
                  </td>
                </tr>
              ) : (
                tabItems.map((item) => {
                  const isBusy = busyId === item.request_id;
                  return (
                    <tr key={item.request_id}>
                      <td style={{ fontWeight: 600 }}>{item.name}</td>
                      <td>{item.email}</td>
                      <td>{item.hospital}</td>
                      <td style={{ fontFamily: 'monospace', fontSize: 12 }}>{item.device_id}</td>
                      <td style={{ fontSize: 13, color: '#475569' }}>
                        {new Date(item.reviewed_at || item.updated_at).toLocaleString()}
                      </td>
                      <td>
                        {activeTab === 'APPROVED' ? (
                          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                            <span className={`badge ${item.token_claimed_at ? 'badge-success' : 'badge-warning'}`}>
                              {item.token_claimed_at ? 'Token Active' : 'Awaiting Claim'}
                            </span>
                            <button
                              className="btn btn-danger"
                              style={{ padding: '5px 10px', fontSize: 12 }}
                              disabled={isBusy || !isOnline}
                              onClick={() => void handleRevoke(item)}
                            >
                              <ShieldAlert size={13} /> Revoke
                            </button>
                          </div>
                        ) : activeTab === 'REJECTED' ? (
                          <span style={{ fontSize: 12, color: '#64748b' }}>
                            {item.rejection_reason || 'No reason provided'}
                          </span>
                        ) : (
                          <span className="badge badge-danger">REVOKED</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
