import React, { useState } from 'react';
import {
  AlertTriangle, ArrowUpDown, Download, FileSearch, History,
  RefreshCw, Search, ShieldCheck, X,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

const FRIENDLY_EVENT = {
  AUTH_LOGIN_SUCCESS: 'User signed in',
  AUTH_LOGIN_FAILED: 'Login attempt failed',
  AUTH_LOGOUT: 'User signed out',
  INCIDENT_OPENED: 'Incident opened',
  INCIDENT_CREATED: 'Incident created',
  INCIDENT_STATUS_CHANGED: 'Incident status changed',
  ANOMALY_DETECTED: 'Anomaly detected',
  SERVICE_HEALTH_CHANGED: 'Service health changed',
  RCA_ANALYZED: 'Root-cause analysis completed',
  EVIDENCE_REGISTERED: 'Evidence registered',
  DIAGNOSTIC_SESSION_COMPLETED: 'Diagnostic session completed',
  INVARIANT_EVALUATED: 'Behavioral rule evaluated',
  REMEDIATION_RECOMMENDED: 'Recommendation generated',
  APPROVAL_GRANTED: 'Recovery request approved',
  APPROVAL_REJECTED: 'Recovery request rejected',
};

function friendlyEvent(code) {
  if (FRIENDLY_EVENT[code]) return FRIENDLY_EVENT[code];
  return String(code || 'Event').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function outcomeDisplay(code) {
  const map = {
    APPROVAL_REQUIRE: 'APPROVAL_REQUIRED',
    ESCALATION_REQUI: 'ESCALATION_REQUIRED',
    ALLOWED_FOR_SIMU: 'ALLOWED_FOR_SIMULATION',
    INSUFF_EVID: 'INSUFFICIENT_EVIDENCE',
  };
  return map[code] || String(code || 'UNKNOWN');
}

export function AuditHistoryPage({
  items = [],
  total = 0,
  summary = null,
  chainState = { status: 'NOT_CHECKED', result: null, checkedAt: null },
  filters = {},
  onFiltersChange,
  userRole = 'VIEWER',
  backendUnavailable = false,
  lastUpdated = null,
  onRefresh,
  onExportCsv,
  onVerifyIntegrity,
  onNavigate,
}) {
  const [detailEvent, setDetailEvent] = useState(null);
  const isAdmin = String(userRole).toUpperCase() === 'ADMIN';

  const limit = filters.limit || 25;
  const offset = filters.offset || 0;
  const pageNo = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  const resetFilters = () => onFiltersChange({
    q: '', actor_id: '', entity_type: 'ALL', outcome: 'ALL', actor_kind: 'ALL',
    range: 'ALL', custom_start: '', custom_end: '', sort_dir: 'desc', limit: 25, offset: 0,
  });

  const handleKpiClick = (kind) => {
    if (kind === 'ALL') onFiltersChange({ ...filters, outcome: 'ALL', actor_kind: 'ALL', offset: 0 });
    if (kind === 'SUCCESS') onFiltersChange({ ...filters, outcome: 'SUCCESS_GROUP', actor_kind: 'ALL', offset: 0 });
    if (kind === 'FAILED') onFiltersChange({ ...filters, outcome: 'FAILED_GROUP', actor_kind: 'ALL', offset: 0 });
    if (kind === 'SYSTEM') onFiltersChange({ ...filters, actor_kind: 'SYSTEM', outcome: 'ALL', offset: 0 });
    if (kind === 'USER') onFiltersChange({ ...filters, actor_kind: 'USER', outcome: 'ALL', offset: 0 });
  };

  const modules = Object.keys(summary?.by_module || {}).sort();
  const chainRes = chainState?.result;

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Showing last received audit records.
        </div>
      )}

      {/* SECTION 1 — HEADER */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <History size={18} />
              <strong style={{ fontSize: 16 }}>Audit History</strong>
              <span className="dim" style={{ fontSize: 11 }}>Append-only · Read-only</span>
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Last Refresh: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
              {' · '}Zero edit/delete controls — immutable history.
            </div>
          </div>

          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search activities"
                placeholder="Search action, actor, ID..."
                value={filters.q || ''}
                onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', width: 185 }}
              />
            </div>
            <select aria-label="Time range" value={filters.range || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, range: e.target.value, offset: 0 })}>
              <option value="ALL">All Time</option>
              <option value="1h">Last hour</option>
              <option value="24h">Last 24 hours</option>
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
              <option value="custom">Custom range</option>
            </select>
            {filters.range === 'custom' && (
              <>
                <input type="datetime-local" aria-label="Start time" value={filters.custom_start || ''} onChange={(e) => onFiltersChange({ ...filters, custom_start: e.target.value, offset: 0 })} />
                <input type="datetime-local" aria-label="End time" value={filters.custom_end || ''} onChange={(e) => onFiltersChange({ ...filters, custom_end: e.target.value, offset: 0 })} />
              </>
            )}
            <select aria-label="Filter by module" value={filters.entity_type || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, entity_type: e.target.value, offset: 0 })}>
              <option value="ALL">All Modules</option>
              {modules.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
            <select aria-label="Filter by result" value={filters.outcome || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, outcome: e.target.value, offset: 0 })}>
              <option value="ALL">All Results</option>
              <option value="SUCCESS_GROUP">Success</option>
              <option value="FAILED_GROUP">Failed / Denied</option>
              <option value="INSUFF_EVID">Insufficient Evidence</option>
            </select>
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
            {onExportCsv && (
              <button type="button" className="btn btn-sm" onClick={onExportCsv}>
                <Download size={12} /> Export CSV
              </button>
            )}
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE CLICKABLE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="ah-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(165px, 1fr))' }}>
        {[
          { key: 'ALL', label: 'Total Activities', value: summary?.total ?? total, color: undefined, sub: 'Filtered dataset total' },
          { key: 'SUCCESS', label: 'Successful Actions', value: summary?.success_count ?? 0, color: '#22c55e', sub: 'Success / Passed / Approved' },
          { key: 'FAILED', label: 'Failed Actions', value: summary?.failed_count ?? 0, color: '#ef4444', sub: 'Failed / Denied / Blocked' },
          { key: 'SYSTEM', label: 'System Activities', value: summary?.system_count ?? 0, color: '#38bdf8', sub: 'SYSTEM_AGENT' },
          { key: 'USER', label: 'User Activities', value: summary?.user_count ?? 0, color: '#a855f7', sub: 'Human & API principals' },
        ].map((card) => (
          <div
            key={card.key}
            role="button"
            tabIndex={0}
            className="card"
            onClick={() => handleKpiClick(card.key)}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && handleKpiClick(card.key)}
            style={{ cursor: 'pointer' }}
          >
            <div className="card-title">{card.label}</div>
            <div className="kpi-val" style={card.color ? { color: card.color } : undefined}>{card.value}</div>
            <div className="dim" style={{ fontSize: 11 }}>{card.sub}</div>
          </div>
        ))}
      </div>

      {/* SECTION 3 — COMPACT AUDIT INTEGRITY STATUS */}
      <div className="card mt" style={{ padding: '12px 14px' }}>
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div className="row" style={{ gap: 10, flexWrap: 'wrap', fontSize: 12.5 }}>
            <ShieldCheck size={16} />
            <strong>Audit Integrity Status:</strong>
            <Badge
              value={
                chainState.status === 'VERIFIED' ? 'PASSED'
                  : chainState.status === 'INTEGRITY_ISSUE' ? 'FAILED'
                    : chainState.status === 'CHECKING' ? 'PENDING'
                      : 'UNKNOWN'
              }
              label={
                chainState.status === 'VERIFIED' ? 'VERIFIED'
                  : chainState.status === 'INTEGRITY_ISSUE' ? `INTEGRITY_ISSUE (first broken #${chainRes?.first_broken_id})`
                    : chainState.status === 'CHECKING' ? 'CHECKING...'
                      : chainState.status === 'UNAVAILABLE' ? 'UNAVAILABLE'
                        : 'NOT_CHECKED'
              }
            />
            {chainRes?.checked_count != null && <span className="dim mono">{chainRes.checked_count} records checked</span>}
            {chainState.checkedAt && <span className="dim mono">Last verified: {fmtTime(chainState.checkedAt)}</span>}
          </div>
          <button
            type="button"
            className="btn btn-sm"
            disabled={!isAdmin || chainState.status === 'CHECKING'}
            title={!isAdmin ? 'Requires ADMIN role to verify SHA-256 hash chain' : 'Verify tamper-evident SHA-256 chain (read-only)'}
            onClick={onVerifyIntegrity}
          >
            <ShieldCheck size={12} /> {chainState.status === 'CHECKING' ? 'Verifying...' : 'Verify Integrity'}
          </button>
        </div>
        {chainState.status === 'INTEGRITY_ISSUE' && (
          <div className="banner-err mt" style={{ marginBottom: 0, fontSize: 12 }}>
            Security warning: SHA-256 hash-chain mismatch detected starting at audit record #{chainRes?.first_broken_id}. Historical records are preserved untouched — do not rebuild or delete.
          </div>
        )}
      </div>

      {/* SECTION 4 — COMPLETE ACTIVITY HISTORY TABLE */}
      <div className="card mt">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
            <input
              type="text"
              aria-label="Filter by actor"
              placeholder="Filter actor..."
              value={filters.actor_id || ''}
              onChange={(e) => onFiltersChange({ ...filters, actor_id: e.target.value, offset: 0 })}
              style={{ padding: '4px 8px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', width: 145 }}
            />
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onFiltersChange({ ...filters, sort_dir: filters.sort_dir === 'asc' ? 'desc' : 'asc', offset: 0 })}
            >
              <ArrowUpDown size={11} /> {filters.sort_dir === 'asc' ? 'Oldest First' : 'Newest First'}
            </button>
            <button type="button" className="btn btn-sm" onClick={resetFilters}>Clear Filters</button>
          </div>
          <span className="dim" style={{ fontSize: 12 }}>{total} matching event(s)</span>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Audit ID</th>
                <th>Date &amp; Time</th>
                <th>Actor</th>
                <th>Module</th>
                <th>Activity</th>
                <th>Target</th>
                <th>Incident</th>
                <th>Result</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((e) => (
                <tr key={e.audit_id}>
                  <td className="mono">#{e.audit_id}</td>
                  <td className="dim mono" style={{ whiteSpace: 'nowrap' }}>{fmtTime(e.created_at)}</td>
                  <td className="mono">{e.actor_id}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{e.entity_type}</td>
                  <td style={{ fontWeight: 600 }}>{friendlyEvent(e.event_type)}</td>
                  <td className="mono dim" style={{ fontSize: 11 }}>{e.entity_id}</td>
                  <td className="mono">{e.incident_id ? `#${e.incident_id}` : '—'}</td>
                  <td><Badge value={outcomeDisplay(e.outcome)} /></td>
                  <td>
                    <button type="button" className="btn btn-sm" onClick={() => setDetailEvent(e)}>View Details</button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={9} className="empty">No audit activities match the current filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="row mt" style={{ justifyContent: 'space-between', fontSize: 12 }}>
          <span className="dim">Page {pageNo} / {totalPages}</span>
          <div className="row" style={{ gap: 6 }}>
            <button type="button" className="btn btn-sm" disabled={pageNo <= 1} onClick={() => onFiltersChange({ ...filters, offset: Math.max(0, offset - limit) })}>Prev</button>
            <button type="button" className="btn btn-sm" disabled={pageNo >= totalPages} onClick={() => onFiltersChange({ ...filters, offset: offset + limit })}>Next</button>
          </div>
        </div>
      </div>

      {/* SECTION 5 — ON-DEMAND INDIVIDUAL AUDIT DETAILS SIDE DRAWER */}
      {detailEvent && (
        <div
          role="dialog"
          aria-label="Audit event details"
          style={{
            position: 'fixed', top: 0, right: 0, bottom: 0, width: 'min(460px, 100vw)',
            background: '#0b1220', borderLeft: '1px solid rgba(56,189,248,0.45)',
            zIndex: 60, overflowY: 'auto', padding: 18, boxShadow: '-8px 0 32px rgba(0,0,0,0.55)',
          }}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
            <strong style={{ fontSize: 15 }}>Audit Event #{detailEvent.audit_id}</strong>
            <button type="button" className="btn btn-sm" onClick={() => setDetailEvent(null)}><X size={13} /> Close</button>
          </div>
          <div style={{ fontSize: 12.5, lineHeight: 1.6 }}>
            <div className="grid grid-2" style={{ gap: 8, marginBottom: 12 }}>
              <div><span className="dim">Timestamp:</span> <span className="mono">{fmtTime(detailEvent.created_at)}</span></div>
              <div><span className="dim">Actor:</span> <strong className="mono">{detailEvent.actor_id}</strong></div>
              <div><span className="dim">Recorded Role:</span> <Badge value={detailEvent.actor_role} /></div>
              <div><span className="dim">Module:</span> <span className="mono">{detailEvent.entity_type}</span></div>
              <div><span className="dim">Action:</span> <strong>{friendlyEvent(detailEvent.event_type)}</strong></div>
              <div><span className="dim">Target ID:</span> <span className="mono">{detailEvent.entity_id}</span></div>
              <div><span className="dim">Incident:</span> <strong className="mono">{detailEvent.incident_id ? `#${detailEvent.incident_id}` : 'None'}</strong></div>
              <div><span className="dim">Result:</span> <Badge value={outcomeDisplay(detailEvent.outcome)} /></div>
            </div>

            <div className="card" style={{ padding: 10, marginBottom: 12 }}>
              <div className="card-title"><span>Sanitized Metadata</span></div>
              {Object.keys(detailEvent.metadata_redacted || {}).length === 0 ? (
                <div className="dim">No additional metadata recorded.</div>
              ) : (
                <div style={{ fontSize: 12 }}>
                  {Object.entries(detailEvent.metadata_redacted).map(([k, v]) => (
                    <div key={k}><span className="dim mono">{k}:</span> <span className="mono" style={{ wordBreak: 'break-word' }}>{typeof v === 'object' ? JSON.stringify(v) : String(v)}</span></div>
                  ))}
                </div>
              )}
            </div>

            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              {detailEvent.incident_id && onNavigate && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('incidents', detailEvent.incident_id)}><AlertTriangle size={12} /> View Incident</button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('evidence', detailEvent.incident_id)}><FileSearch size={12} /> View Evidence</button>
                </>
              )}
            </div>
            <div className="dim mt" style={{ fontSize: 11 }}>
              Read-only immutable record. Editing, deletion, and re-execution are disabled.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
