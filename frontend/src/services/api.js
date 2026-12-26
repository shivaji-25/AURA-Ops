// Secure cookie + CSRF double-submit client (ZERO localStorage JWT persistence!).
let csrfToken = '';
let unauthorizedHandler = null;

export function setCsrfToken(token) {
  csrfToken = token || '';
}

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

function readCookie(name) {
  if (typeof document === 'undefined') return '';
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m ? decodeURIComponent(m[1]) : '';
}

async function request(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const token = csrfToken || readCookie('aura_ops_csrf');
    if (token) headers['X-CSRF-Token'] = token;
  }

  const res = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: 'include',
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    if (res.status === 401 && unauthorizedHandler && !options.skipAuthRedirect) {
      unauthorizedHandler();
    }
    const err = new Error(data?.error?.message || data?.detail || data?.message || `HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  // Health (public)
  healthLive: () => request('/health/live', { skipAuthRedirect: true }),
  healthReady: () => request('/health', { skipAuthRedirect: true }),

  // Authentication & Session
  login: async (identifier, password) => {
    const data = await request('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ identifier, password }),
      skipAuthRedirect: true,
    });
    setCsrfToken(data?.csrf_token || '');
    return data;
  },
  logout: async () => {
    try {
      await request('/api/v1/auth/logout', { method: 'POST', skipAuthRedirect: true });
    } finally {
      setCsrfToken('');
    }
  },
  me: async () => {
    const data = await request('/api/v1/auth/me', { skipAuthRedirect: true });
    if (data?.csrf_token) setCsrfToken(data.csrf_token);
    return data;
  },

  // User Management (ADMIN only)
  users: () => request('/api/v1/users'),
  createUser: (payload) => request('/api/v1/users', { method: 'POST', body: JSON.stringify(payload) }),
  updateUser: (userId, payload) => request(`/api/v1/users/${userId}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  // Services & Overview
  overviewSummary: (opts = {}) => request('/api/v1/overview/summary', opts),
  overviewActivity: (limit = 8, opts = {}) => request(`/api/v1/overview/activity?limit=${limit}`, opts),
  services: () => request('/api/v1/services'),
  servicesHealthLive: (opts = {}) => request('/api/v1/services/health/live', opts),
  servicesHealthSummary: () => request('/api/v1/services/health/summary'),
  serviceHealth: (id, opts = {}) => request(`/api/v1/services/${id}/health`, opts),
  serviceHistory: (id, limit = 30, opts = {}) => request(`/api/v1/services/${id}/history?limit=${limit}`, opts),
  serviceDetails: (id, windowMinutes = 15, opts = {}) =>
    request(`/api/v1/services/${id}/details?window_minutes=${windowMinutes}`, opts),
  serviceGraph: () => request('/api/v1/services/graph'),
  syncServices: () => request('/api/v1/services/sync', { method: 'POST' }),
  telemetryOverview: (service = 'api-gateway', windowMinutes = 15, opts = {}) =>
    request(`/api/v1/telemetry/overview?service=${encodeURIComponent(service)}&window_minutes=${windowMinutes}`, opts),

  // Incidents & Evidence
  incidents: (limit = 50) => request(`/api/v1/incidents?limit=${limit}`),
  incidentsFiltered: (params = {}, opts = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    return request(`/api/v1/incidents?${sp.toString()}`, opts);
  },
  incidentsSummary: (params = {}, opts = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    return request(`/api/v1/incidents/summary?${sp.toString()}`, opts);
  },
  incidentsExportCsv: async (params = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    const res = await fetch(`/api/v1/incidents/export?${sp.toString()}`, { credentials: 'include' });
    if (!res.ok) {
      if (res.status === 401 && unauthorizedHandler) unauthorizedHandler();
      throw new Error(`Export failed (HTTP ${res.status})`);
    }
    return res.text();
  },
  incidentDetails: (id, opts = {}) => request(`/api/v1/incidents/${id}/details`, opts),
  incidentTelemetry: (id, opts = {}) => request(`/api/v1/incidents/${id}/telemetry`, opts),
  incidentTimeline: (id, opts = {}) => request(`/api/v1/incidents/${id}/timeline`, opts),
  updateIncidentStatus: (id, targetStatus, rationale) =>
    request(`/api/v1/incidents/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ target_status: targetStatus, rationale }),
    }),
  incidentEvidence: (id) => request(`/api/v1/incidents/${id}/evidence`),

  // Evidence Explorer (Module 06)
  evidenceFiltered: (params = {}, opts = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    return request(`/api/v1/evidence?${sp.toString()}`, opts);
  },
  evidenceSummary: (params = {}, opts = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    return request(`/api/v1/evidence/summary?${sp.toString()}`, opts);
  },
  evidenceTimeline: (incidentId = null, limit = 60, opts = {}) => {
    const sp = new URLSearchParams({ limit: String(limit) });
    if (incidentId) sp.set('incident_id', String(incidentId));
    return request(`/api/v1/evidence/timeline?${sp.toString()}`, opts);
  },
  evidenceRecoveryVerification: (incidentId = null, limit = 30, opts = {}) => {
    const sp = new URLSearchParams({ limit: String(limit) });
    if (incidentId) sp.set('incident_id', String(incidentId));
    return request(`/api/v1/evidence/recovery-verification?${sp.toString()}`, opts);
  },
  evidenceDetails: (id, opts = {}) => request(`/api/v1/evidence/${id}/details`, opts),
  evidenceCorrelateTrace: (traceId, opts = {}) =>
    request(`/api/v1/evidence/correlate/trace/${encodeURIComponent(traceId)}`, opts),
  evidenceExportCsv: async (params = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    const res = await fetch(`/api/v1/evidence/export?${sp.toString()}`, { credentials: 'include' });
    if (!res.ok) {
      if (res.status === 401 && unauthorizedHandler) unauthorizedHandler();
      throw new Error(`Evidence export failed (HTTP ${res.status})`);
    }
    return res.text();
  },

  // Anomalies & Detection
  anomalies: (limit = 50) => request(`/api/v1/anomalies?limit=${limit}`),
  anomaliesFiltered: (params = {}, opts = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    return request(`/api/v1/anomalies?${sp.toString()}`, opts);
  },
  anomaliesAnalytics: (params = {}, opts = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    return request(`/api/v1/anomalies/analytics?${sp.toString()}`, opts);
  },
  anomalyTimeline: (service, metricKey, windowMinutes = 60, opts = {}) =>
    request(`/api/v1/anomalies/timeline?service=${encodeURIComponent(service)}&metric_key=${encodeURIComponent(metricKey)}&window_minutes=${windowMinutes}`, opts),
  anomalyDetails: (id, opts = {}) => request(`/api/v1/anomalies/${id}/details`, opts),
  anomaliesExportCsv: async (params = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    const res = await fetch(`/api/v1/anomalies/export?${sp.toString()}`, { credentials: 'include' });
    if (!res.ok) {
      if (res.status === 401 && unauthorizedHandler) unauthorizedHandler();
      throw new Error(`Export failed (HTTP ${res.status})`);
    }
    return res.text();
  },
  anomaliesSummary: () => request('/api/v1/anomalies/summary'),
  detectionStatus: (opts = {}) => request('/api/v1/detection/status', opts),
  detectionModels: (opts = {}) => request('/api/v1/detection/models', opts),
  runDetection: (payload = { window_minutes: 30, step_sec: 15 }) =>
    request('/api/v1/detection/run', { method: 'POST', body: JSON.stringify(payload) }),
  trainModels: (payload = { window_minutes: 60, step_sec: 15 }) =>
    request('/api/v1/detection/train', { method: 'POST', body: JSON.stringify(payload) }),

  // RCA
  rcaSummary: (opts = {}) => request('/api/v1/rca/summary', opts),
  rcaIncidents: (params = {}, opts = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '' && v !== 'ALL') sp.set(k, String(v));
    });
    return request(`/api/v1/rca/incidents?${sp.toString()}`, opts);
  },
  rcaIncidentContext: (incidentId, opts = {}) => request(`/api/v1/rca/incidents/${incidentId}/context`, opts),
  rcaHistory: (incidentId, opts = {}) => request(`/api/v1/rca/incidents/${incidentId}/history`, opts),
  rcaLatest: (incidentId, opts = {}) => request(`/api/v1/rca/incidents/${incidentId}`, opts),
  rcaCompare: (baseId, targetId, opts = {}) =>
    request(`/api/v1/rca/compare?base_id=${encodeURIComponent(baseId)}&target_id=${encodeURIComponent(targetId)}`, opts),
  rcaExportReport: async (analysisId, format = 'json') => {
    const res = await fetch(`/api/v1/rca/analyses/${encodeURIComponent(analysisId)}/export?format=${encodeURIComponent(format)}`, {
      credentials: 'include',
    });
    if (!res.ok) {
      if (res.status === 401 && unauthorizedHandler) unauthorizedHandler();
      throw new Error(`RCA export failed (HTTP ${res.status})`);
    }
    return res.text();
  },
  rcaAnalyze: (incidentId, body = {}) => request(`/api/v1/rca/analyze/${incidentId}`, { method: 'POST', body: JSON.stringify(body) }),

  // Active Diagnostics
  probes: () => request('/api/v1/diagnostics/probes'),
  diagnosticHistory: (incidentId) => request(`/api/v1/diagnostics/incidents/${incidentId}/history`),
  diagnosticSession: (sessionId) => request(`/api/v1/diagnostics/sessions/${sessionId}`),
  diagnosticUtilities: (incidentId) => request(`/api/v1/diagnostics/incidents/${incidentId}/utilities`),

  // Behavioral Invariants
  invariants: () => request('/api/v1/invariants'),
  invariantsSummary: () => request('/api/v1/invariants/summary'),
  invariantEvaluations: (limit = 50) => request(`/api/v1/invariants/evaluations?limit=${limit}`),
  invariantViolations: (limit = 50) => request(`/api/v1/invariants/violations?limit=${limit}`),
  invariantSchedulerStatus: () => request('/api/v1/invariants/scheduler/status'),
  evaluateInvariant: (code) => request(`/api/v1/invariants/${encodeURIComponent(code)}/evaluate`, { method: 'POST' }),
  evaluateAllInvariants: () => request('/api/v1/invariants/evaluate-all', { method: 'POST' }),

  // Remediation, Approvals & Verification (SIMULATION_ONLY)
  remediationActions: () => request('/api/v1/remediation/actions'),
  recommendations: (limit = 50) => request(`/api/v1/remediation/recommendations?limit=${limit}`),
  recommendForIncident: (incidentId, body = {}) =>
    request(`/api/v1/remediation/recommend/${incidentId}`, { method: 'POST', body: JSON.stringify(body) }),
  approvals: (limit = 50) => request(`/api/v1/approvals?limit=${limit}`),
  approve: (id, rationale) =>
    request(`/api/v1/approvals/${id}/approve`, { method: 'POST', body: JSON.stringify({ rationale }) }),
  reject: (id, rationale) =>
    request(`/api/v1/approvals/${id}/reject`, { method: 'POST', body: JSON.stringify({ rationale }) }),
  simulate: (recId, scenario = 'SIMULATED_SUCCESS') =>
    request(`/api/v1/remediation/simulate/${recId}`, { method: 'POST', body: JSON.stringify({ scenario }) }),
  remediationHistory: (incidentId) => request(`/api/v1/remediation/history/${incidentId}`),
  verification: (executionId) => request(`/api/v1/verification/${executionId}`),

  // Audit
  auditEvents: (limit = 50) => request(`/api/v1/audit?limit=${limit}`),
  verifyAuditChain: () => request('/api/v1/audit/verify-chain'),
};
