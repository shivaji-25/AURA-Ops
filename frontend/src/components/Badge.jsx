import React from 'react';

const TONE_MAP = {
  UP: 'badge-green',
  PASSED: 'badge-green',
  APPROVED: 'badge-green',
  VERIFIED_SUCCESS: 'badge-green',
  ALLOWED_FOR_SIMULATION: 'badge-green',
  LIVE_API_EXECUTABLE: 'badge-green',
  READY: 'badge-green',
  OK: 'badge-green',
  COMPLETED: 'badge-green',
  SIMULATED_COMPLETED: 'badge-green',

  PENDING: 'badge-amber',
  APPROVAL_REQUIRED: 'badge-amber',
  PARTIAL_RECOVERY: 'badge-amber',
  PARTIAL_LIVE_API: 'badge-amber',
  INSUFFICIENT_EVIDENCE: 'badge-amber',
  MEDIUM: 'badge-amber',
  MANUAL_TEST: 'badge-amber',
  DEGRADED: 'badge-amber',
  SIMULATION_ONLY: 'badge-amber',
  SIMULATED_VERIFICATION: 'badge-amber',
  WARNING: 'badge-amber',
  INCONCLUSIVE: 'badge-amber',

  DOWN: 'badge-red',
  FAILED: 'badge-red',
  REJECTED: 'badge-red',
  CRITICAL: 'badge-red',
  HIGH: 'badge-red',
  VERIFIED_FAILURE: 'badge-red',
  DENIED: 'badge-red',
  ESCALATION_REQUIRED: 'badge-red',
  SIMULATED_FAILED: 'badge-red',
  SIMULATED_ROLLBACK_FAILED: 'badge-red',
  BEHAVIORAL_ANOMALY: 'badge-red',

  OPEN: 'badge-blue',
  RECOVERING: 'badge-blue',
  STARTING: 'badge-blue',
  STALE: 'badge-amber',
  AUTO_DETECTED: 'badge-violet',
  REQUIRES_RO_DB_APPROVAL: 'badge-violet',
  COMBINED_ANOMALY: 'badge-violet',
  OPERATIONAL_ANOMALY: 'badge-blue',
  SUPPORTING: 'badge-green',
  CONTRADICTING: 'badge-amber',
  MISSING: 'badge-muted',
  UNAVAILABLE: 'badge-muted',
  UNKNOWN: 'badge-muted',
  NEUTRAL: 'badge-muted',
  LIKELIHOOD_UNAVAILABLE: 'badge-muted',
  LOW: 'badge-blue',
};

export function Badge({ value, label }) {
  const key = String(value || 'UNKNOWN').toUpperCase();
  const cls = TONE_MAP[key] || 'badge-muted';
  return <span className={`badge ${cls}`}>{label || value || 'UNKNOWN'}</span>;
}

export function fmtTime(ts) {
  if (!ts) return '—';
  try {
    return new Date(ts).toLocaleString();
  } catch {
    return String(ts);
  }
}
