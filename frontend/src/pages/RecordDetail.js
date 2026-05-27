import React, { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api/client';

const CATEGORY_LABELS = {
  FUEL_COMBUSTION:       'Fuel Combustion',
  ELECTRICITY:           'Purchased Electricity',
  BUSINESS_TRAVEL_AIR:   'Business Travel — Air',
  BUSINESS_TRAVEL_HOTEL: 'Business Travel — Hotel',
  BUSINESS_TRAVEL_GROUND:'Business Travel — Ground',
  PURCHASED_GOODS:       'Purchased Goods & Services',
};

function Field({ label, value, mono }) {
  return (
    <div>
      <div className="detail-field-label">{label}</div>
      <div className={`detail-field-value${mono ? '' : ''}`} style={mono ? { fontFamily: 'var(--font-mono)' } : {}}>
        {value ?? <span style={{ color: 'var(--text-muted)' }}>—</span>}
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  const map = {
    PENDING:  ['badge-pending',  '○ Pending Review'],
    FLAGGED:  ['badge-flagged',  '⚠ Flagged'],
    APPROVED: ['badge-approved', '✓ Approved & Locked'],
    REJECTED: ['badge-rejected', '✗ Rejected'],
  };
  const [cls, label] = map[status] || ['badge-pending', status];
  return <span className={`badge ${cls}`} style={{ fontSize: 13, padding: '4px 12px' }}>{label}</span>;
}

function FlagList({ flags }) {
  if (!flags.length) return (
    <div style={{ fontSize: 13, color: 'var(--green)', padding: '8px 0' }}>
      ✓ No flags — this record looks clean
    </div>
  );
  return (
    <div className="flag-list">
      {flags.map(f => (
        <div key={f.id} className={`flag-item ${f.severity.toLowerCase()}`}>
          <div>
            <div className="flag-code" style={{ color: f.severity === 'ERROR' ? 'var(--red)' : 'var(--amber)' }}>
              [{f.severity}] {f.code}
            </div>
            <div className="flag-message">{f.message}</div>
          </div>
        </div>
      ))}
    </div>
  );
}

function RawDataPanel({ rawRecord }) {
  if (!rawRecord) return null;
  const entries = Object.entries(rawRecord.raw_data || {}).filter(([, v]) => v !== null && v !== '');
  return (
    <details className="raw-accordion">
      <summary>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="9 18 15 12 9 6"/></svg>
        Show raw source row (row #{rawRecord.row_number})
        {rawRecord.parse_error && (
          <span className="badge badge-error" style={{ marginLeft: 8 }}>Parse Error</span>
        )}
      </summary>
      {rawRecord.parse_error && (
        <div className="alert alert-error" style={{ marginTop: 8 }}>{rawRecord.parse_error}</div>
      )}
      <div className="raw-data-grid">
        {entries.map(([k, v]) => (
          <div className="raw-kv" key={k}>
            <div className="raw-key">{k}</div>
            <div className="raw-val">{String(v)}</div>
          </div>
        ))}
      </div>
    </details>
  );
}

function EditHistory({ history }) {
  if (!history.length) return null;
  return (
    <div style={{ marginTop: 12 }}>
      <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 6, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Edit History</div>
      {history.map((h, i) => (
        <div key={i} style={{ fontSize: 12, color: 'var(--text-secondary)', padding: '4px 0', borderBottom: '1px solid var(--border-soft)' }}>
          <span className="mono" style={{ color: 'var(--text-muted)' }}>{h.changed_at?.slice(0, 19).replace('T', ' ')}</span>
          {' · '}
          <span style={{ color: 'var(--text-primary)' }}>{h.changed_by}</span>
          {' changed '}
          <span className="mono">{h.field}</span>
          {': '}
          <span style={{ color: 'var(--red)', textDecoration: 'line-through' }}>{h.old_value}</span>
          {' → '}
          <span style={{ color: 'var(--green)' }}>{h.new_value}</span>
        </div>
      ))}
    </div>
  );
}

function CommentThread({ comments, onAdd, locked }) {
  const [text, setText] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    if (!text.trim()) return;
    setSubmitting(true);
    await onAdd(text.trim());
    setText('');
    setSubmitting(false);
  };

  return (
    <div>
      {comments.length > 0 && (
        <div className="comment-list">
          {comments.map(c => (
            <div key={c.id} className="comment">
              <div className="comment-meta">{c.author_name} · {new Date(c.created_at).toLocaleString()}</div>
              <div className="comment-text">{c.text}</div>
            </div>
          ))}
        </div>
      )}
      <textarea
        placeholder="Add analyst note (e.g. 'Confirmed with facilities team — meter reading correct')"
        value={text}
        onChange={e => setText(e.target.value)}
        rows={3}
        disabled={locked}
      />
      <button
        className="btn btn-ghost btn-sm"
        style={{ marginTop: 8 }}
        onClick={submit}
        disabled={!text.trim() || submitting || locked}
      >
        {submitting ? 'Posting…' : 'Post Comment'}
      </button>
    </div>
  );
}

function RejectModal({ onConfirm, onCancel, loading }) {
  const [reason, setReason] = useState('');
  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 100
    }}>
      <div style={{ background: 'var(--bg-surface)', border: '1px solid var(--border)', borderRadius: 'var(--radius-lg)', padding: 24, width: 420 }}>
        <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 12 }}>Reject Record</div>
        <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 14 }}>
          Provide a reason for rejection. This will be stored in the audit trail.
        </p>
        <div className="form-group">
          <label>Rejection Reason *</label>
          <textarea value={reason} onChange={e => setReason(e.target.value)} placeholder="e.g. Duplicate of record #42, incorrect meter ID…" rows={3} />
        </div>
        <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
          <button className="btn btn-ghost" onClick={onCancel}>Cancel</button>
          <button className="btn btn-danger" onClick={() => onConfirm(reason)} disabled={!reason.trim() || loading}>
            {loading ? 'Rejecting…' : 'Confirm Reject'}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function RecordDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [record, setRecord] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [showReject, setShowReject] = useState(false);
  const [activeTab, setActiveTab] = useState('details');

  const load = useCallback(() => {
    setLoading(true);
    api.getRecord(id)
      .then(setRecord)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const doApprove = async () => {
    setActionLoading(true);
    setActionError(null);
    try {
      await api.approveRecord(id);
      load();
    } catch (e) {
      setActionError(e.data?.error || e.message);
      if (e.data?.blocking_flags) {
        setActionError(`Cannot approve: ${e.data.blocking_flags.join(', ')} must be resolved first`);
      }
    } finally { setActionLoading(false); }
  };

  const doReject = async (reason) => {
    setActionLoading(true);
    try {
      await api.rejectRecord(id, reason);
      setShowReject(false);
      load();
    } catch (e) {
      setActionError(e.message);
    } finally { setActionLoading(false); }
  };

  const doComment = async (text) => {
    await api.commentRecord(id, text);
    load();
  };

  if (loading) return <div className="loading-center"><div className="spinner" /><span>Loading record…</span></div>;
  if (error)   return <div className="alert alert-error">Failed to load record: {error}</div>;
  if (!record) return null;

  const hasErrors = record.flags.some(f => f.severity === 'ERROR');
  const isLocked  = record.is_locked;

  return (
    <div>
      {showReject && (
        <RejectModal
          onConfirm={doReject}
          onCancel={() => setShowReject(false)}
          loading={actionLoading}
        />
      )}

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 20 }}>
        <div>
          <button className="btn btn-ghost btn-sm" onClick={() => navigate(-1)} style={{ marginBottom: 10 }}>← Back</button>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div className="page-title">Record #{record.id}</div>
            <StatusBadge status={record.status} />
            {isLocked && <span className="badge badge-info">🔒 Locked</span>}
          </div>
          <div className="page-subtitle">
            {record.scope_label} · {record.category_label}
          </div>
        </div>

        {/* Action buttons */}
        {!isLocked && (
          <div style={{ display: 'flex', gap: 10 }}>
            <button
              className="btn btn-danger"
              onClick={() => setShowReject(true)}
              disabled={actionLoading || record.status === 'REJECTED'}
            >
              ✗ Reject
            </button>
            <button
              className="btn btn-success"
              onClick={doApprove}
              disabled={actionLoading || hasErrors || record.status === 'APPROVED'}
              title={hasErrors ? 'Resolve ERROR flags before approving' : ''}
            >
              {actionLoading ? '…' : '✓ Approve & Lock'}
            </button>
          </div>
        )}
      </div>

      {actionError && <div className="alert alert-error" style={{ marginBottom: 14 }}>{actionError}</div>}
      {hasErrors && !isLocked && (
        <div className="alert alert-error" style={{ marginBottom: 14 }}>
          ⛔ This record has {record.flags.filter(f => f.severity === 'ERROR').length} ERROR flag(s). Resolve them before approving, or reject the record.
        </div>
      )}
      {record.status === 'REJECTED' && record.rejection_reason && (
        <div className="alert alert-error" style={{ marginBottom: 14 }}>
          <strong>Rejection reason:</strong> {record.rejection_reason}
        </div>
      )}

      {/* Tabs */}
      <div className="tabs">
        {[['details', 'Details'], ['flags', `Flags (${record.flags.length})`], ['comments', `Comments (${record.comments.length})`], ['audit', 'Audit Trail']].map(([key, label]) => (
          <button key={key} className={`tab${activeTab === key ? ' active' : ''}`} onClick={() => setActiveTab(key)}>
            {label}
          </button>
        ))}
      </div>

      {activeTab === 'details' && (
        <div>
          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-title">Activity Data</div>
            <div className="detail-grid">
              <Field label="Scope" value={record.scope_label} />
              <Field label="Category" value={record.category_label} />
              <Field label="Activity Value (source)" value={`${parseFloat(record.activity_value).toLocaleString()} ${record.activity_unit}`} mono />
              <Field label="Normalized Value" value={record.normalized_value ? `${parseFloat(record.normalized_value).toLocaleString()} ${record.normalized_unit}` : '— not computable'} mono />
              <Field label="Period Start" value={record.period_start} mono />
              <Field label="Period End" value={record.period_end} mono />
              <Field label="Source Entity" value={record.source_entity} mono />
              <Field label="Source Reference" value={record.source_reference} mono />
            </div>
            {record.description && (
              <div style={{ marginTop: 12, paddingTop: 12, borderTop: '1px solid var(--border-soft)' }}>
                <div className="detail-field-label">Description</div>
                <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 3, lineHeight: 1.6 }}>
                  {record.description}
                </div>
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-title" style={{ marginBottom: 12 }}>Source Row</div>
            <RawDataPanel rawRecord={record.raw_record} />
          </div>
        </div>
      )}

      {activeTab === 'flags' && (
        <div className="card">
          <div className="card-title" style={{ marginBottom: 12 }}>
            Quality Flags
            {record.flags.length > 0 && (
              <span style={{ marginLeft: 8, fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-muted)' }}>
                {record.flags.filter(f => f.severity === 'ERROR').length} errors · {record.flags.filter(f => f.severity === 'WARNING').length} warnings
              </span>
            )}
          </div>
          <FlagList flags={record.flags} />
        </div>
      )}

      {activeTab === 'comments' && (
        <div className="card">
          <div className="card-title" style={{ marginBottom: 12 }}>Analyst Notes</div>
          <CommentThread comments={record.comments} onAdd={doComment} locked={isLocked} />
          {isLocked && (
            <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 8 }}>
              Record is locked — no new comments can be added
            </div>
          )}
        </div>
      )}

      {activeTab === 'audit' && (
        <div className="card">
          <div className="card-title" style={{ marginBottom: 12 }}>Audit Trail</div>
          <div className="detail-grid">
            <Field label="Created At" value={new Date(record.created_at).toLocaleString()} mono />
            <Field label="Last Updated" value={new Date(record.updated_at).toLocaleString()} mono />
            <Field label="Approved By" value={record.approved_by_name} />
            <Field label="Approved At" value={record.approved_at ? new Date(record.approved_at).toLocaleString() : null} mono />
          </div>
          <EditHistory history={record.edit_history || []} />
          {(!record.edit_history || record.edit_history.length === 0) && (
            <div style={{ fontSize: 13, color: 'var(--text-muted)', marginTop: 8 }}>No edits recorded</div>
          )}
        </div>
      )}
    </div>
  );
}
