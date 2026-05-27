import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';

function ScopeBar({ scope1, scope2, scope3 }) {
  const total = scope1 + scope2 + scope3 || 1;
  return (
    <div style={{ marginTop: 12 }}>
      <div style={{ display: 'flex', gap: 4, height: 8, borderRadius: 4, overflow: 'hidden' }}>
        <div style={{ width: `${(scope1 / total) * 100}%`, background: 'var(--scope1)', borderRadius: 4 }} />
        <div style={{ width: `${(scope2 / total) * 100}%`, background: 'var(--scope2)', borderRadius: 4 }} />
        <div style={{ width: `${(scope3 / total) * 100}%`, background: 'var(--scope3)', borderRadius: 4 }} />
      </div>
      <div style={{ display: 'flex', gap: 16, marginTop: 8 }}>
        {[['Scope 1', scope1, 'var(--scope1)'], ['Scope 2', scope2, 'var(--scope2)'], ['Scope 3', scope3, 'var(--scope3)']].map(([label, val, color]) => (
          <div key={label} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
            <div style={{ width: 8, height: 8, borderRadius: 2, background: color }} />
            <span style={{ color: 'var(--text-muted)' }}>{label}</span>
            <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>{val}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  const map = { DONE: ['badge-approved', '✓ Done'], PROCESSING: ['badge-info', '⟳ Processing'], FAILED: ['badge-error', '✗ Failed'] };
  const [cls, label] = map[status] || ['badge-pending', status];
  return <span className={`badge ${cls}`}>{label}</span>;
}

function SourceBadge({ type }) {
  const map = { SAP: ['var(--scope1)', 'SAP'], UTILITY: ['var(--scope2)', 'UTILITY'], TRAVEL: ['var(--scope3)', 'TRAVEL'] };
  const [color, label] = map[type] || ['var(--text-muted)', type];
  return (
    <span className="badge" style={{ background: `${color}18`, color }}>
      {label}
    </span>
  );
}

export default function Dashboard({ onStatsLoad }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    api.getDashboard()
      .then(d => {
        setData(d);
        if (onStatsLoad) {
          onStatsLoad((d.status_counts?.pending || 0) + (d.status_counts?.flagged || 0));
        }
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [onStatsLoad]);

  if (loading) return <div className="loading-center"><div className="spinner" /><span>Loading dashboard…</span></div>;
  if (error) return <div className="alert alert-error">Failed to load dashboard: {error}</div>;

  const { status_counts, scope_counts, category_breakdown, flag_breakdown, recent_batches } = data;

  const categoryLabels = {
    FUEL_COMBUSTION: 'Fuel Combustion',
    ELECTRICITY: 'Electricity',
    BUSINESS_TRAVEL_AIR: 'Air Travel',
    BUSINESS_TRAVEL_HOTEL: 'Hotel',
    BUSINESS_TRAVEL_GROUND: 'Ground Transport',
    PURCHASED_GOODS: 'Purchased Goods',
  };

  return (
    <div>
      <div className="page-header">
        <div className="page-title">Dashboard</div>
        <div className="page-subtitle">ESG data ingestion and review status</div>
      </div>

      {/* Status cards */}
      <div className="stat-grid">
        {[
          ['Total Records', status_counts.total, '', 'var(--text-primary)'],
          ['Pending Review', status_counts.pending, 'stat-pending', 'var(--text-secondary)'],
          ['Flagged', status_counts.flagged, 'stat-flagged', 'var(--amber)'],
          ['Approved', status_counts.approved, 'stat-approved', 'var(--green)'],
          ['Rejected', status_counts.rejected, 'stat-rejected', 'var(--red)'],
        ].map(([label, val, cls, color]) => (
          <div key={label} className={`stat-card ${cls}`}>
            <div className="stat-label">{label}</div>
            <div className="stat-value" style={{ color }}>{val ?? 0}</div>
          </div>
        ))}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, marginBottom: 24 }}>
        {/* Scope breakdown */}
        <div className="card">
          <div className="card-title">Records by GHG Scope</div>
          <ScopeBar
            scope1={scope_counts.scope_1}
            scope2={scope_counts.scope_2}
            scope3={scope_counts.scope_3}
          />
        </div>

        {/* Category breakdown */}
        <div className="card">
          <div className="card-title">By Category</div>
          <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
            {(category_breakdown || []).slice(0, 6).map(({ category, count }) => {
              const max = category_breakdown[0]?.count || 1;
              return (
                <div key={category} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ width: 130, fontSize: 12, color: 'var(--text-secondary)', flexShrink: 0 }}>
                    {categoryLabels[category] || category}
                  </div>
                  <div style={{ flex: 1, background: 'var(--bg-raised)', borderRadius: 3, height: 6, overflow: 'hidden' }}>
                    <div style={{ width: `${(count / max) * 100}%`, height: '100%', background: 'var(--blue)', borderRadius: 3 }} />
                  </div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: 12, color: 'var(--text-muted)', width: 28, textAlign: 'right' }}>{count}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        {/* Recent batches */}
        <div className="card">
          <div className="card-title" style={{ marginBottom: 12 }}>Recent Ingestion Batches</div>
          {(recent_batches || []).length === 0 ? (
            <div className="empty-state" style={{ padding: '20px 0' }}>
              <div className="empty-state-text">No batches yet</div>
              <div className="empty-state-sub">Upload a file to get started</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {recent_batches.map(b => (
                <div
                  key={b.id}
                  onClick={() => navigate(`/batches`)}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 10,
                    padding: '8px 10px', borderRadius: 'var(--radius)',
                    background: 'var(--bg-raised)', cursor: 'pointer',
                    transition: 'background 0.1s',
                  }}
                  onMouseEnter={e => e.currentTarget.style.background = 'var(--bg-hover)'}
                  onMouseLeave={e => e.currentTarget.style.background = 'var(--bg-raised)'}
                >
                  <SourceBadge type={b.source_type} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 12, color: 'var(--text-secondary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {b.filename}
                    </div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      {new Date(b.uploaded_at).toLocaleDateString()} · {b.row_count} rows
                    </div>
                  </div>
                  <StatusBadge status={b.status} />
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Top flags */}
        <div className="card">
          <div className="card-title" style={{ marginBottom: 12 }}>Top Flag Types</div>
          {(flag_breakdown || []).length === 0 ? (
            <div className="empty-state" style={{ padding: '20px 0' }}>
              <div className="empty-state-text">No flags raised</div>
              <div className="empty-state-sub">Ingest data to see quality issues</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {flag_breakdown.map(({ code, severity, count }) => (
                <div key={code} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span className={`badge ${severity === 'ERROR' ? 'badge-error' : 'badge-warning'}`} style={{ flexShrink: 0 }}>
                    {severity}
                  </span>
                  <span style={{ flex: 1, fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-secondary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {code}
                  </span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: 12, color: 'var(--text-muted)' }}>×{count}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
