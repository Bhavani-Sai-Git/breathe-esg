import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';

function StatusBadge({ status }) {
  const map = {
    PENDING:  ['badge-pending',  '○ Pending'],
    FLAGGED:  ['badge-flagged',  '⚠ Flagged'],
    APPROVED: ['badge-approved', '✓ Approved'],
    REJECTED: ['badge-rejected', '✗ Rejected'],
  };
  const [cls, label] = map[status] || ['badge-pending', status];
  return <span className={`badge ${cls}`}>{label}</span>;
}

function ScopeBadge({ scope }) {
  const map = { 1: 'badge-scope1', 2: 'badge-scope2', 3: 'badge-scope3' };
  return <span className={`badge ${map[scope]}`}>Scope {scope}</span>;
}

function FlagCount({ count, errorCount }) {
  if (!count) return <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>—</span>;
  return (
    <span>
      {errorCount > 0 && <span className="badge badge-error" style={{ marginRight: 4 }}>{errorCount} ERR</span>}
      {count - errorCount > 0 && <span className="badge badge-warning">{count - errorCount} WARN</span>}
    </span>
  );
}

const CATEGORY_LABELS = {
  FUEL_COMBUSTION:       'Fuel Combustion',
  ELECTRICITY:           'Electricity',
  BUSINESS_TRAVEL_AIR:   'Air Travel',
  BUSINESS_TRAVEL_HOTEL: 'Hotel',
  BUSINESS_TRAVEL_GROUND:'Ground Transport',
  PURCHASED_GOODS:       'Purchased Goods',
};

export default function Records() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Filter state
  const [filters, setFilters] = useState({
    status:   searchParams.get('status') || '',
    scope:    searchParams.get('scope')  || '',
    category: '',
    batch:    searchParams.get('batch')  || '',
    search:   '',
    page:     1,
  });

  const load = useCallback(() => {
    setLoading(true);
    api.getRecords(filters)
      .then(res => { setRecords(res.results); setTotal(res.count); })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [filters]);

  useEffect(() => { load(); }, [load]);

  const setFilter = (key, value) => {
    setFilters(f => ({ ...f, [key]: value, page: 1 }));
  };

  const totalPages = Math.ceil(total / 50);

  return (
    <div>
      <div className="page-header">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div>
            <div className="page-title">Activity Records</div>
            <div className="page-subtitle">{total} records · normalized emission activity data</div>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={load}>↻ Refresh</button>
        </div>
      </div>

      {/* Filter bar */}
      <div className="filter-bar">
        <select value={filters.status} onChange={e => setFilter('status', e.target.value)}>
          <option value="">All Statuses</option>
          <option value="PENDING">Pending</option>
          <option value="FLAGGED">Flagged</option>
          <option value="APPROVED">Approved</option>
          <option value="REJECTED">Rejected</option>
        </select>

        <select value={filters.scope} onChange={e => setFilter('scope', e.target.value)}>
          <option value="">All Scopes</option>
          <option value="1">Scope 1 — Direct</option>
          <option value="2">Scope 2 — Electricity</option>
          <option value="3">Scope 3 — Value Chain</option>
        </select>

        <select value={filters.category} onChange={e => setFilter('category', e.target.value)}>
          <option value="">All Categories</option>
          {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>

        <input
          type="search"
          placeholder="Search description, entity…"
          value={filters.search}
          onChange={e => setFilter('search', e.target.value)}
        />

        {(filters.status || filters.scope || filters.category || filters.batch || filters.search) && (
          <button className="btn btn-ghost btn-sm" onClick={() => setFilters({ status: '', scope: '', category: '', batch: '', search: '', page: 1 })}>
            Clear filters
          </button>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="loading-center"><div className="spinner" /><span>Loading records…</span></div>
      ) : records.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">🔍</div>
          <div className="empty-state-text">No records found</div>
          <div className="empty-state-sub">Try adjusting your filters or upload data first</div>
        </div>
      ) : (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Scope / Category</th>
                  <th>Activity</th>
                  <th>Normalized</th>
                  <th>Period</th>
                  <th>Source</th>
                  <th>Flags</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {records.map(r => (
                  <tr key={r.id} onClick={() => navigate(`/records/${r.id}`)}>
                    <td className="mono" style={{ color: 'var(--text-muted)' }}>{r.id}</td>
                    <td>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                        <ScopeBadge scope={r.scope} />
                        <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          {CATEGORY_LABELS[r.category] || r.category}
                        </span>
                      </div>
                    </td>
                    <td>
                      <span className="mono" style={{ color: 'var(--text-primary)' }}>
                        {parseFloat(r.activity_value).toLocaleString()}
                      </span>
                      <span style={{ fontSize: 11, color: 'var(--text-muted)', marginLeft: 4 }}>
                        {r.activity_unit}
                      </span>
                    </td>
                    <td>
                      {r.normalized_value ? (
                        <>
                          <span className="mono" style={{ color: 'var(--teal)' }}>
                            {parseFloat(r.normalized_value).toLocaleString()}
                          </span>
                          <span style={{ fontSize: 11, color: 'var(--text-muted)', marginLeft: 4 }}>
                            {r.normalized_unit}
                          </span>
                        </>
                      ) : (
                        <span style={{ color: 'var(--red)', fontSize: 12 }}>—</span>
                      )}
                    </td>
                    <td style={{ fontSize: 12, color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      {r.period_start ? (
                        <>
                          {r.period_start}<br />
                          <span style={{ color: 'var(--text-muted)' }}>{r.period_end || '—'}</span>
                        </>
                      ) : <span style={{ color: 'var(--text-muted)' }}>—</span>}
                    </td>
                    <td>
                      <div style={{ maxWidth: 160 }}>
                        <div className="mono" style={{ fontSize: 11, color: 'var(--text-secondary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {r.source_entity || '—'}
                        </div>
                        {r.description && (
                          <div style={{ fontSize: 11, color: 'var(--text-muted)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 160 }}>
                            {r.description}
                          </div>
                        )}
                      </div>
                    </td>
                    <td><FlagCount count={r.flag_count} errorCount={r.error_flag_count} /></td>
                    <td><StatusBadge status={r.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {totalPages > 1 && (
            <div className="pagination">
              <span>{total} total · page {filters.page} of {totalPages}</span>
              <button className="btn btn-ghost btn-xs" disabled={filters.page === 1} onClick={() => setFilters(f => ({ ...f, page: f.page - 1 }))}>← Prev</button>
              <button className="btn btn-ghost btn-xs" disabled={filters.page >= totalPages} onClick={() => setFilters(f => ({ ...f, page: f.page + 1 }))}>Next →</button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
