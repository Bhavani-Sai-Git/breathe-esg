import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';

function StatusBadge({ status }) {
  const map = {
    DONE:       ['badge-approved', '✓ Done'],
    PROCESSING: ['badge-info',    '⟳ Processing'],
    FAILED:     ['badge-error',   '✗ Failed'],
  };
  const [cls, label] = map[status] || ['badge-pending', status];
  return <span className={`badge ${cls}`}>{label}</span>;
}

function SourceBadge({ type }) {
  const map = {
    SAP:     ['var(--scope1)', '⬡ SAP'],
    UTILITY: ['var(--scope2)', '⚡ UTILITY'],
    TRAVEL:  ['var(--scope3)', '✈ TRAVEL'],
  };
  const [color, label] = map[type] || ['var(--text-muted)', type];
  return <span className="badge" style={{ background: `${color}18`, color }}>{label}</span>;
}

function MiniBar({ pending, flagged, approved, rejected }) {
  const total = pending + flagged + approved + rejected || 1;
  const segments = [
    [approved, 'var(--green)'],
    [pending,  'var(--text-muted)'],
    [flagged,  'var(--amber)'],
    [rejected, 'var(--red)'],
  ];
  return (
    <div style={{ display: 'flex', gap: 2, height: 6, width: 120, borderRadius: 3, overflow: 'hidden' }}>
      {segments.map(([count, color], i) =>
        count > 0 ? (
          <div key={i} style={{ width: `${(count / total) * 100}%`, background: color }} />
        ) : null
      )}
    </div>
  );
}

export default function Batches() {
  const [batches, setBatches] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [expanded, setExpanded] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    api.getBatches()
      .then(setBatches)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading-center"><div className="spinner" /><span>Loading batches…</span></div>;
  if (error)   return <div className="alert alert-error">Failed to load batches: {error}</div>;

  return (
    <div>
      <div className="page-header">
        <div className="page-title">Ingestion Batches</div>
        <div className="page-subtitle">Every file upload and its processing status</div>
      </div>

      {batches.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">📂</div>
          <div className="empty-state-text">No batches yet</div>
          <div className="empty-state-sub">Upload a file from the Upload Data page</div>
        </div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Source</th>
                <th>Filename</th>
                <th>Uploaded</th>
                <th>Status</th>
                <th>Rows</th>
                <th>Errors</th>
                <th>Record Health</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {batches.map(b => (
                <React.Fragment key={b.id}>
                  <tr onClick={() => setExpanded(expanded === b.id ? null : b.id)}>
                    <td className="mono" style={{ color: 'var(--text-muted)' }}>#{b.id}</td>
                    <td><SourceBadge type={b.source_type} /></td>
                    <td>
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: 12, color: 'var(--text-secondary)' }}>
                        {b.filename}
                      </span>
                    </td>
                    <td style={{ color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      {new Date(b.uploaded_at).toLocaleString()}
                    </td>
                    <td><StatusBadge status={b.status} /></td>
                    <td className="mono">{b.row_count}</td>
                    <td>
                      {b.error_count > 0
                        ? <span className="badge badge-error">{b.error_count} errors</span>
                        : <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>—</span>
                      }
                    </td>
                    <td>
                      <MiniBar
                        pending={b.pending_count}
                        flagged={b.flagged_count}
                        approved={b.approved_count}
                        rejected={b.rejected_count}
                      />
                    </td>
                    <td>
                      <button
                        className="btn btn-ghost btn-xs"
                        onClick={e => { e.stopPropagation(); navigate(`/records?batch=${b.id}`); }}
                      >
                        View Records →
                      </button>
                    </td>
                  </tr>

                  {/* Expanded row: record summary + processing notes */}
                  {expanded === b.id && (
                    <tr>
                      <td colSpan={9} style={{ background: 'var(--bg-raised)', padding: '12px 16px' }}>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr) 1fr', gap: 16 }}>
                          {[
                            ['Pending',  b.pending_count,  'var(--text-secondary)'],
                            ['Flagged',  b.flagged_count,  'var(--amber)'],
                            ['Approved', b.approved_count, 'var(--green)'],
                            ['Rejected', b.rejected_count, 'var(--red)'],
                          ].map(([label, count, color]) => (
                            <div key={label}>
                              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 2 }}>{label}</div>
                              <div style={{ fontFamily: 'var(--font-mono)', fontSize: 18, color }}>{count}</div>
                            </div>
                          ))}
                          {b.processing_notes && (
                            <div style={{ gridColumn: '5', borderLeft: '1px solid var(--border)', paddingLeft: 16 }}>
                              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>Processing Notes</div>
                              <pre style={{ fontSize: 11, color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', maxHeight: 80, overflowY: 'auto', margin: 0 }}>
                                {b.processing_notes}
                              </pre>
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
