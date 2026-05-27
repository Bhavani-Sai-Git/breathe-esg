// api/client.js — Centralized API communication
// All requests go through here. Base URL from env or proxy fallback.

const BASE_URL = process.env.REACT_APP_API_URL || '';

async function request(path, options = {}) {
  const url = `${BASE_URL}/api${path}`;
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw Object.assign(new Error(err.error || 'Request failed'), { status: res.status, data: err });
  }

  // 204 No Content
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  // Dashboard
  getDashboard: () => request('/dashboard/'),

  // Batches
  getBatches: () => request('/batches/'),
  getBatch: (id) => request(`/batches/${id}/`),

  // Records
  getRecords: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== '' && v != null)
    ).toString();
    return request(`/records/${qs ? `?${qs}` : ''}`);
  },
  getRecord: (id) => request(`/records/${id}/`),
  updateRecord: (id, data) =>
    request(`/records/${id}/`, { method: 'PATCH', body: JSON.stringify(data) }),
  approveRecord: (id) =>
    request(`/records/${id}/approve/`, { method: 'POST', body: '{}' }),
  rejectRecord: (id, reason) =>
    request(`/records/${id}/reject/`, { method: 'POST', body: JSON.stringify({ reason }) }),
  commentRecord: (id, text) =>
    request(`/records/${id}/comment/`, { method: 'POST', body: JSON.stringify({ text }) }),

  // Ingestion
  ingestFile: (sourceType, file) => {
    const formData = new FormData();
    formData.append('file', file);
    return fetch(`${BASE_URL}/api/ingest/${sourceType}/`, {
      method: 'POST',
      body: formData,
    }).then(async (res) => {
      const json = await res.json();
      if (!res.ok) throw Object.assign(new Error(json.error || 'Upload failed'), { data: json });
      return json;
    });
  },
};
