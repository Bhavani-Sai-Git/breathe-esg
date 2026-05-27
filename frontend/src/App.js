import React, { useState, useEffect } from 'react';
import { BrowserRouter, Routes, Route, NavLink, Navigate } from 'react-router-dom';
import Dashboard from './pages/Dashboard';
import Ingest from './pages/Ingest';
import Batches from './pages/Batches';
import Records from './pages/Records';
import RecordDetail from './pages/RecordDetail';
import { api } from './api/client';

function Sidebar({ pendingCount }) {
  return (
    <nav className="sidebar">
      <div className="sidebar-section">
        <div className="sidebar-label">Overview</div>
        <NavLink to="/dashboard" className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg>
          Dashboard
        </NavLink>
      </div>

      <div className="sidebar-section">
        <div className="sidebar-label">Ingestion</div>
        <NavLink to="/ingest" className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
          Upload Data
        </NavLink>
        <NavLink to="/batches" className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
          Batches
        </NavLink>
      </div>

      <div className="sidebar-section">
        <div className="sidebar-label">Review</div>
        <NavLink to="/records" className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
          All Records
          {pendingCount > 0 && <span className="sidebar-badge">{pendingCount}</span>}
        </NavLink>
        <NavLink
          to="/records?status=FLAGGED"
          className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
          Flagged
        </NavLink>
        <NavLink
          to="/records?status=APPROVED&locked=true"
          className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
          Audit Log
        </NavLink>
      </div>
    </nav>
  );
}

export default function App() {
  const [pendingCount, setPendingCount] = useState(0);

  useEffect(() => {
    api.getDashboard()
      .then(d => setPendingCount((d.status_counts?.pending || 0) + (d.status_counts?.flagged || 0)))
      .catch(() => {});
  }, []);

  return (
    <BrowserRouter>
      <div className="app-shell">
        <header className="topbar">
          <span className="topbar-logo">◈ BREATHE ESG</span>
          <div className="topbar-divider" />
          <span className="topbar-subtitle">emissions data platform</span>
          <div className="topbar-spacer" />
          <span className="topbar-tenant">Demo Corp Ltd</span>
        </header>

        <Sidebar pendingCount={pendingCount} />

        <main className="main-content">
          <Routes>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard onStatsLoad={setPendingCount} />} />
            <Route path="/ingest" element={<Ingest />} />
            <Route path="/batches" element={<Batches />} />
            <Route path="/records" element={<Records />} />
            <Route path="/records/:id" element={<RecordDetail />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
