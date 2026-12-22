import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ConnectivityProvider } from './context/ConnectivityContext';
import { AuditLogsPage } from './pages/AuditLogsPage';
import { DashboardPage } from './pages/DashboardPage';
import { LoginPage } from './pages/LoginPage';
import { ManageUsersPage } from './pages/ManageUsersPage';
import { RecordDetailPage } from './pages/RecordDetailPage';
import { StaffManagementPage } from './pages/StaffManagementPage';

function ProtectedRoutes() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}>
        Loading hospital portal...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <Layout>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/records/:recordId" element={<RecordDetailPage />} />
        <Route
          path="/manage-users"
          element={
            user.role === 'CHIEF_DOCTOR' ? <ManageUsersPage /> : <Navigate to="/" replace />
          }
        />
        <Route
          path="/staff"
          element={
            user.role === 'CHIEF_DOCTOR' ? <StaffManagementPage /> : <Navigate to="/" replace />
          }
        />
        <Route
          path="/audit-logs"
          element={
            user.role === 'CHIEF_DOCTOR' ? <AuditLogsPage /> : <Navigate to="/" replace />
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

export default function App(): React.ReactElement {
  return (
    <BrowserRouter>
      <ConnectivityProvider>
        <AuthProvider>
          <ProtectedRoutes />
        </AuthProvider>
      </ConnectivityProvider>
    </BrowserRouter>
  );
}
