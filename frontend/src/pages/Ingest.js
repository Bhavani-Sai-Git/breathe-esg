import React, { useState, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';

const SOURCES = [
  {
    key: 'SAP',
    label: 'SAP Fuel / Procurement',
    color: 'var(--scope1)',
    icon: '⬡',
    description: 'SAP ALV flat file export (MB51 material documents). CSV format exported from the ALV grid.',
    accepts: '.csv,.txt',
    fields: ['Posting Date', 'Material Doc.', 'Material Description', 'Plant', 'Movement Type', 'Quantity', 'UoM', 'Amount', 'Currency'],
    notes: [
      'Supports German (DD.MM.YYYY) and English date formats',
      'German column headers are auto-mapped (Buchungsdatum, Menge, Werk…)',
      'Movement type 101 (goods receipt) rows are skipped — not consumption',
      'Unknown SAP UoM codes will be flagged for manual review',
    ],
  },
  {
    key: 'UTILITY',
    label: 'Utility Electricity',
    color: 'var(--scope2)',
    icon: '⚡',
    description: 'Utility portal CSV export. Works with BESCOM, TATA Power, Adani, and most Indian utility portal formats.',
    accepts: '.csv',
    fields: ['Account Number', 'Meter ID', 'Billing Period Start', 'Billing Period End', 'Consumption (kWh)', 'Tariff Category'],
    notes: [
      '"Units" is treated as kWh (Indian utility convention) — flagged as ambiguous',
      'MWh is auto-converted to kWh',
      'Overlapping billing periods for the same meter are flagged',
      'Billing periods outside 20–45 days are flagged for review',
    ],
  },
  {
    key: 'TRAVEL',
    label: 'Corporate Travel',
    color: 'var(--scope3)',
    icon: '✈',
    description: 'Concur or Navan expense report CSV export. One row per expense item.',
    accepts: '.csv',
    fields: ['Employee ID', 'Expense Type', 'Transaction Date', 'Amount', 'Currency', 'Origin', 'Destination', 'Nights'],
    notes: [
      'Flight distances computed from IATA codes using haversine formula',
      'Covers 50+ Indian airports and 30+ international hubs',
      'Hotel rows without night counts are flagged',
      'Non-INR currencies stored as-is with a warning flag',
    ],
  },
];

function UploadZone({ source, onUpload, loading }) {
  const [drag, setDrag] = useState(false);
  const inputRef = useRef();

  const handleFile = (file) => {
    if (file) onUpload(file);
  };

  return (
    <div>
      <div
        className={`upload-zone${drag ? ' drag-over' : ''}`}
        onClick={() => inputRef.current.click()}
        onDragOver={e => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); handleFile(e.dataTransfer.files[0]); }}
      >
        <div className="upload-zone-icon" style={{ color: source.color }}>{source.icon}</div>
        {loading ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, justifyContent: 'center' }}>
            <div className="spinner" />
            <span className="upload-zone-text">Processing…</span>
          </div>
        ) : (
          <>
            <div className="upload-zone-text">Drop your {source.label} export here</div>
            <div className="upload-zone-sub">or click to browse · {source.accepts.toUpperCase()} files only</div>
          </>
        )}
      </div>
      <input
        ref={inputRef}
        type="file"
        accept={source.accepts}
        style={{ display: 'none' }}
        onChange={e => handleFile(e.target.files[0])}
      />
    </div>
  );
}

function IngestionResult({ result, error }) {
  if (error) {
    return (
      <div className="result-banner result-error">
        <strong>Ingestion failed:</strong> {error}
      </div>
    );
  }
  if (!result) return null;

  const { summary, batch_id } = result;
  return (
    <div className="result-banner result-success">
      <div style={{ marginBottom: 10 }}>
        ✓ Batch #{batch_id} processed successfully
      </div>
      <div className="result-grid">
        {[
          ['Processed', summary.processed, 'var(--green)'],
          ['Flagged', summary.flagged, 'var(--amber)'],
          ['Skipped', summary.skipped, 'var(--text-muted)'],
          ['Errors', summary.errors, summary.errors > 0 ? 'var(--red)' : 'var(--text-muted)'],
        ].map(([label, val, color]) => (
          <div key={label} className="result-stat">
            <div className="result-stat-val" style={{ color }}>{val}</div>
            <div className="result-stat-lbl">{label}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function Ingest() {
  const [activeTab, setActiveTab] = useState('SAP');
  const [loading, setLoading] = useState({});
  const [results, setResults] = useState({});
  const [errors, setErrors] = useState({});
  const navigate = useNavigate();

  const source = SOURCES.find(s => s.key === activeTab);

  const handleUpload = async (file) => {
    setLoading(l => ({ ...l, [activeTab]: true }));
    setResults(r => ({ ...r, [activeTab]: null }));
    setErrors(e => ({ ...e, [activeTab]: null }));
    try {
      const result = await api.ingestFile(activeTab, file);
      setResults(r => ({ ...r, [activeTab]: result }));
    } catch (err) {
      setErrors(e => ({ ...e, [activeTab]: err.message || 'Upload failed' }));
    } finally {
      setLoading(l => ({ ...l, [activeTab]: false }));
    }
  };

  return (
    <div>
      <div className="page-header">
        <div className="page-title">Upload Data</div>
        <div className="page-subtitle">Ingest emissions activity data from enterprise sources</div>
      </div>

      <div className="tabs">
        {SOURCES.map(s => (
          <button
            key={s.key}
            className={`tab${activeTab === s.key ? ' active' : ''}`}
            onClick={() => setActiveTab(s.key)}
            style={activeTab === s.key ? { color: s.color, borderBottomColor: s.color } : {}}
          >
            {s.icon} {s.label}
          </button>
        ))}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 340px', gap: 20 }}>
        <div>
          <UploadZone source={source} onUpload={handleUpload} loading={loading[activeTab]} />
          <IngestionResult result={results[activeTab]} error={errors[activeTab]} />

          {results[activeTab] && (
            <div style={{ display: 'flex', gap: 10, marginTop: 16 }}>
              <button className="btn btn-primary" onClick={() => navigate('/records?status=FLAGGED')}>
                Review Flagged Records
              </button>
              <button className="btn btn-ghost" onClick={() => navigate('/records')}>
                View All Records
              </button>
            </div>
          )}
        </div>

        {/* Source info panel */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="card card-sm">
            <div className="card-title">About This Source</div>
            <p style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.6 }}>
              {source.description}
            </p>
          </div>

          <div className="card card-sm">
            <div className="card-title">Expected Columns</div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
              {source.fields.map(f => (
                <span key={f} style={{
                  fontFamily: 'var(--font-mono)', fontSize: 11,
                  background: 'var(--bg-raised)', border: '1px solid var(--border)',
                  borderRadius: 4, padding: '2px 6px', color: 'var(--text-secondary)'
                }}>
                  {f}
                </span>
              ))}
            </div>
          </div>

          <div className="card card-sm">
            <div className="card-title">Ingestion Notes</div>
            <ul style={{ paddingLeft: 16, margin: 0, display: 'flex', flexDirection: 'column', gap: 6 }}>
              {source.notes.map((n, i) => (
                <li key={i} style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.5 }}>{n}</li>
              ))}
            </ul>
          </div>

          <div className="card card-sm" style={{ background: 'var(--amber-bg)', border: '1px solid rgba(245,158,11,0.2)' }}>
            <div className="card-title" style={{ color: 'var(--amber)' }}>Prototype Limit</div>
            <p style={{ fontSize: 12, color: 'var(--amber)', opacity: 0.85, lineHeight: 1.5 }}>
              Files processed synchronously. Max ~10 MB / ~10k rows. Above this, async processing (Celery) would be needed.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
