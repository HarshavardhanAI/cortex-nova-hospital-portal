import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { Activity, FileText, LogOut, Menu, Users, Wifi, WifiOff, X } from 'lucide-react';
import { apiFetch } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useConnectivity } from '../context/ConnectivityContext';
import type { ParamedicListResponse } from '../types/clinical';

export function Layout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const { isOnline, apiAvailable, dbAvailable, reconnectedNotice } = useConnectivity();
  const [pendingCount, setPendingCount] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (user?.role !== 'CHIEF_DOCTOR' || !isOnline) return;
    let active = true;
    const fetchCount = () => {
      apiFetch<ParamedicListResponse>('/paramedics/requests?status=PENDING')
        .then((res) => {
          if (active) setPendingCount(res.pending_count);
        })
        .catch(() => {
          // ignore transient poll failures
        });
    };
    fetchCount();
    const timer = window.setInterval(fetchCount, 10000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [user?.role, isOnline]);

  return (
    <div className="app-shell">
      {menuOpen && (
        <div
          className="sidebar-backdrop"
          aria-hidden="true"
          onClick={() => setMenuOpen(false)}
        />
      )}

      <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
          <div>
            <div className="sidebar-brand">Cortex Nova</div>
            <div className="sidebar-sub">Hospital Server</div>
          </div>
          <button
            type="button"
            className="sidebar-close-btn"
            aria-label="Close navigation menu"
            onClick={() => setMenuOpen(false)}
          >
            <X size={20} />
          </button>
        </div>

        <nav>
          <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
            <FileText size={17} />
            Clinical Record
          </NavLink>
          {user?.role === 'CHIEF_DOCTOR' && (
            <NavLink to="/manage-users" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              <Users size={17} />
              <span>Manage Users</span>
              {pendingCount > 0 && (
                <span className="nav-badge">{pendingCount}</span>
              )}
            </NavLink>
          )}
        </nav>

        <div className="sidebar-footer">
          <button
            className="btn btn-outline"
            style={{ width: '100%', padding: '8px 10px', fontSize: 13 }}
            onClick={() => void logout()}
          >
            <LogOut size={14} />
            Sign Out
          </button>
        </div>
      </aside>

      <div className="main-content">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="Open navigation menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen(true)}
            >
              <Menu size={20} />
            </button>
            <Activity size={18} color="#0f3d5e" style={{ flexShrink: 0 }} />
            <span className="topbar-title">
              {user?.staff_profile?.hospital_name || 'Cortex Nova General Hospital'}
            </span>
          </div>

          <div className="topbar-badges">
            <span className={`badge ${isOnline ? 'badge-success' : 'badge-danger'}`}>
              {isOnline ? <Wifi size={13} /> : <WifiOff size={13} />}
              {isOnline ? 'ONLINE' : 'OFFLINE'}
            </span>
            <span className={`badge ${apiAvailable && dbAvailable ? 'badge-neutral' : 'badge-warning'}`}>
              <span
                aria-hidden="true"
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: '50%',
                  backgroundColor: apiAvailable && dbAvailable ? '#16a34a' : '#dc2626',
                  display: 'inline-block',
                  flexShrink: 0,
                }}
              />
              DB: {dbAvailable ? 'Connected' : 'Unavailable'}
            </span>
          </div>
        </header>

        {reconnectedNotice && (
          <div
            style={{
              background: '#dcfce7',
              color: '#166534',
              padding: '10px 16px',
              fontSize: 13,
              fontWeight: 600,
              borderBottom: '1px solid #bbf7d0',
            }}
          >
            ONLINE — Connection to the hospital server has been restored.
          </div>
        )}

        <main className="page-body">{children}</main>
      </div>
    </div>
  );
}
