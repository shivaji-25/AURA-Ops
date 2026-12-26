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

  // Services
  services: () => request('/api/v1/services'),
  servicesHealthSummary: () => request('/api/v1/services/health/summary'),
  serviceDetails: (id, windowMinutes = 15, opts = {}) =>
    request(`/api/v1/services/${id}/details?window_minutes=${windowMinutes}`, opts),
  serviceGraph: () => request('/api/v1/services/graph'),
  syncServices: () => request('/api/v1/services/sync', { method: 'POST' }),
  telemetryOverview: (service = 'api-gateway', windowMinutes = 15) =>
    request(`/api/v1/telemetry/overview?service=${encodeURIComponent(service)}&window_minutes=${windowMinutes}`),

  // Incidents & Evidence
  incidents: (limit = 50) => request(`/api/v1/incidents?limit=${limit}`),
  incidentEvidence: (id) => request(`/api/v1/incidents/${id}/evidence`),

  // Anomalies & Detection
  anomalies: (limit = 50) => request(`/api/v1/anomalies?limit=${limit}`),
  anomaliesSummary: () => request('/api/v1/anomalies/summary'),
  detectionStatus: () => request('/api/v1/detection/status'),
  detectionModels: () => request('/api/v1/detection/models'),

  // RCA
  rcaHistory: (incidentId) => request(`/api/v1/rca/incidents/${incidentId}/history`),
  rcaLatest: (incidentId) => request(`/api/v1/rca/incidents/${incidentId}`),
  rcaAnalyze: (incidentId) => request(`/api/v1/rca/analyze/${incidentId}`, { method: 'POST', body: JSON.stringify({}) }),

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
