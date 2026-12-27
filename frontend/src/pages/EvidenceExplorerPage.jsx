import React, { useMemo, useState } from 'react';
import {
  AlertTriangle, ExternalLink, FileSearch, GitBranch, RefreshCw, Search, X,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

const SOURCE_TABS = [
  { id: 'ALL', label: 'All Evidence' },
  { id: 'METRIC', label: 'Metrics' },
  { id: 'LOG', label: 'Logs' },
  { id: 'TRACE', label: 'Traces' },
  { id: 'ADDITIONAL', label: 'Additional Evidence' },
];

const FRIENDLY_CAUSE = {
  CPU_SATURATION: 'CPU Saturation',
  MEMORY_PRESSURE: 'Memory Pressure',
  DB_POOL_EXHAUSTION: 'Database Connection Pool Exhaustion',
  SLOW_DATABASE: 'Slow Database Queries',
  DOWNSTREAM_LATENCY: 'Slow Dependent Service',
  SERVICE_UNAVAILABLE: 'Service Unavailable',
  NETWORK_DELAY: 'Network Delay / Timeout',
  APP_EXCEPTION: 'Application Error',
  EXCESSIVE_LOAD: 'Excessive Request Load',
  DEPENDENCY_FAILURE: 'Dependency Failure',
  UNKNOWN_CAUSE: 'Insufficient Evidence',
};

function friendlyCause(cat) {
  return FRIENDLY_CAUSE[cat] || String(cat || 'Unknown').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function EvidenceExplorerPage({
  items = [],
  total = 0,
  summary = null,
  incidents = [],
  incidentContext = null,
  services = [],
  filters = {},
  onFiltersChange,
  selectedDetail = null,
  detailLoading = false,
  traceCorrelation = null,
  traceLoading = false,
  backendUnavailable = false,
  lastUpdated = null,
  onRefresh,
  onSelectEvidence,
  onCloseDetail,
  onCorrelateTrace,
  onCloseTrace,
  onNavigate,
}) {
  const [selectedCandidateCode, setSelectedCandidateCode] = useState('');

  const activeTab = ['ALL', 'METRIC', 'LOG', 'TRACE', 'ADDITIONAL'].includes(filters.source_type)
    ? filters.source_type
    : 'ALL';

  const handleTab = (tabId) => {
    onFiltersChange && onFiltersChange({ ...filters, source_type: tabId, offset: 0 });
  };

  // Mutually exclusive 5-card counts straight from backend SQL aggregation
  const totalCount = summary?.total ?? 0;
  const metricCount = summary?.metric_count ?? 0;
  const logCount = summary?.log_count ?? 0;
  const traceCount = summary?.trace_count ?? 0;
  const additionalCount = typeof summary?.additional_count === 'number'
    ? summary.additional_count
    : Math.max(0, totalCount - (metricCount + logCount + traceCount));

  const missingReqCount = summary?.missing_requirements_count ?? 0;

  // Incident & optional RCA candidate context
  const incident = incidentContext?.incident || null;
  const analysis = incidentContext?.analysis || null;
  const candidates = incidentContext?.candidates || [];
  const tiedTop = candidates.filter((c) => c.rank_position === 1 && c.is_tied);
  const activeCandidate = useMemo(() => {
    if (selectedCandidateCode) {
      const found = candidates.find((c) => c.cause_code === selectedCandidateCode);
      if (found) return found;
    }
    return candidates[0] || null;
  }, [candidates, selectedCandidateCode]);

  const totalPages = Math.max(1, Math.ceil(total / (filters.limit || 25)));
  const currentPage = Math.floor((filters.offset || 0) / (filters.limit || 25)) + 1;

  const evDetail = selectedDetail?.evidence || null;
  const gLinks = selectedDetail?.grafana_links || {};

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Showing last received evidence.
        </div>
      )}

      {/* SECTION 1 — HEADER & SELECTORS */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <FileSearch size={18} />
              <strong style={{ fontSize: 16 }}>Evidence Explorer</strong>
              <Badge value={backendUnavailable ? 'DEGRADED' : 'CONNECTED'} />
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Scope: {filters.incident_id ? `Incident #${filters.incident_id}` : 'All Incidents'}
              {' · '}Last Refresh: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
            </div>
          </div>
          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <select
              aria-label="Select incident"
              value={filters.incident_id || ''}
              onChange={(e) => {
                setSelectedCandidateCode('');
                onFiltersChange({ ...filters, incident_id: e.target.value, offset: 0 });
              }}
              style={{ maxWidth: 230 }}
            >
              <option value="">All Incidents</option>
              {incidents.map((inc) => (
                <option key={inc.incident_id} value={String(inc.incident_id)}>
                  #{inc.incident_id} — {inc.title}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by service"
              value={filters.service_id || ''}
              onChange={(e) => onFiltersChange({ ...filters, service_id: e.target.value, offset: 0 })}
            >
              <option value="">All Services</option>
              {services.map((s) => <option key={s.service_id} value={String(s.service_id)}>{s.name}</option>)}
            </select>
            <select
              aria-label="Filter by source"
              value={activeTab}
              onChange={(e) => handleTab(e.target.value)}
            >
              {SOURCE_TABS.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
            </select>
            <select
              aria-label="Time range"
              value={filters.range || 'ALL'}
              onChange={(e) => onFiltersChange({ ...filters, range: e.target.value, offset: 0 })}
            >
              <option value="ALL">Incident / All Time</option>
              <option value="15m">Last 15 minutes</option>
              <option value="1h">Last hour</option>
              <option value="24h">Last 24 hours</option>
              <option value="custom">Custom range</option>
            </select>
            {filters.range === 'custom' && (
              <>
                <input
                  type="datetime-local"
                  aria-label="Custom start"
                  value={filters.custom_start || ''}
                  onChange={(e) => onFiltersChange({ ...filters, custom_start: e.target.value, offset: 0 })}
                />
                <input
                  type="datetime-local"
                  aria-label="Custom end"
                  value={filters.custom_end || ''}
                  onChange={(e) => onFiltersChange({ ...filters, custom_end: e.target.value, offset: 0 })}
                />
              </>
            )}
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE CLICKABLE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="evidence-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        {[
          { id: 'ALL', label: 'Total Evidence', val: totalCount, sub: `${summary?.available_count ?? 0} available · ${summary?.unavailable_count ?? 0} unavail` },
          { id: 'METRIC', label: 'Metric Evidence', val: metricCount, sub: 'Prometheus' },
          { id: 'LOG', label: 'Log Evidence', val: logCount, sub: 'Redacted Loki' },
          { id: 'TRACE', label: 'Trace Evidence', val: traceCount, sub: 'Tempo spans' },
          { id: 'ADDITIONAL', label: 'Additional Evidence', val: additionalCount, sub: 'Diagnostics & Invariants' },
        ].map((card) => (
          <div
            key={card.id}
            role="button"
            tabIndex={0}
            className="card"
            onClick={() => handleTab(card.id)}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && handleTab(card.id)}
            style={{
              cursor: 'pointer',
              borderColor: activeTab === card.id ? '#38bdf8' : undefined,
            }}
          >
            <div className="card-title">{card.label}</div>
            <div className="kpi-val">{card.val}</div>
            <div className="dim" style={{ fontSize: 11 }}>{card.sub}</div>
          </div>
        ))}
      </div>

      {/* SECTION 3 — COMPACT SELECTED INCIDENT SUMMARY */}
      {filters.incident_id && (
        <div className="card mt" style={{ padding: '12px 14px' }}>
          <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
            <div style={{ fontSize: 12.5, lineHeight: 1.55 }}>
              <strong>{incident ? `Incident #${incident.incident_id}: ${incident.title}` : `Incident #${filters.incident_id}`}</strong>
              {' · '}Service: <strong className="mono">{incident?.service_name || '—'}</strong>
              {' · '}First Abnormal: <span className="mono">{incidentContext?.first_abnormal_observed_at ? fmtTime(incidentContext.first_abnormal_observed_at) : (incident?.started_at ? fmtTime(incident.started_at) : 'Unknown')}</span>
              {' · '}Suspected Cause:{' '}
              <strong>
                {!analysis
                  ? 'Root-cause analysis not yet performed.'
                  : (analysis.analysis_status === 'INSUFFICIENT_EVIDENCE' || !activeCandidate || activeCandidate.cause_category === 'UNKNOWN_CAUSE'
                      ? 'Insufficient Evidence.'
                      : friendlyCause(activeCandidate.cause_category))}
              </strong>
              {' · '}Missing Requirements: <span className="mono">{missingReqCount}</span> <span className="dim">(not counted as collected)</span>
            </div>
            {tiedTop.length > 1 && (
              <div className="row" style={{ gap: 6, fontSize: 12 }}>
                <span className="dim">Tied candidate:</span>
                <select
                  aria-label="Select suspected candidate"
                  value={activeCandidate?.cause_code || ''}
                  onChange={(e) => setSelectedCandidateCode(e.target.value)}
                >
                  {tiedTop.map((c) => (
                    <option key={c.cause_code} value={c.cause_code}>
                      {friendlyCause(c.cause_category)} ({c.service_name})
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
        </div>
      )}

      {/* SECTION 4 — FIVE EVIDENCE SOURCE TABS */}
      <div className="row mt" role="tablist" aria-label="Evidence source tabs" style={{ gap: 6, flexWrap: 'wrap' }}>
        {SOURCE_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={activeTab === t.id}
            className={`btn btn-sm ${activeTab === t.id ? 'btn-primary' : ''}`}
            onClick={() => handleTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* SECTION 5 — MAIN FULL-WIDTH EVIDENCE TABLE */}
      <div className="card mt">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search evidence"
                placeholder="Search observation, metric, trace..."
                value={filters.q || ''}
                onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', minWidth: 210 }}
              />
            </div>
            <select
              aria-label="Filter by classification"
              value={filters.stance || 'ALL'}
              onChange={(e) => onFiltersChange({ ...filters, stance: e.target.value, offset: 0 })}
            >
              <option value="ALL">All Classifications</option>
              <option value="SUPPORTING">SUPPORTING</option>
              <option value="CONTRADICTING">CONTRADICTING</option>
              <option value="NEUTRAL">NEUTRAL</option>
            </select>
            <label
              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer' }}
              title="Include evidence from MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents"
            >
              <input
                type="checkbox"
                checked={filters.operational_only === false}
                onChange={(e) => onFiltersChange({ ...filters, operational_only: !e.target.checked, offset: 0 })}
              />
              Include test data
            </label>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onFiltersChange({ ...filters, sort_by: 'observed_at', sort_dir: filters.sort_dir === 'asc' ? 'desc' : 'asc', offset: 0 })}
            >
              Time {filters.sort_dir === 'asc' ? '↑' : '↓'}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onFiltersChange({
                q: '', incident_id: '', service_id: '', source_type: 'ALL', external_system: 'ALL',
                stance: 'ALL', data_quality_status: 'ALL', trace_id: '', range: 'ALL',
                custom_start: '', custom_end: '', operational_only: true, sort_by: 'observed_at', sort_dir: 'desc', limit: 25, offset: 0,
              })}
            >
              Clear Filters
            </button>
          </div>
          <span className="dim" style={{ fontSize: 12 }}>{total} matching record(s)</span>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Observed At</th>
                <th>Service</th>
                <th>Source</th>
                <th>Type</th>
                <th>Observation</th>
                <th>Classification</th>
                <th>Availability</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((e) => (
                <tr key={e.evidence_id}>
                  <td className="dim mono" style={{ whiteSpace: 'nowrap' }}>{fmtTime(e.observed_at)}</td>
                  <td className="mono">{e.service_name || '—'}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{e.external_system}</td>
                  <td><Badge value={e.source_type} /></td>
                  <td style={{ maxWidth: 340, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={e.summary_redacted}>
                    {e.summary_redacted}
                  </td>
                  <td><Badge value={e.stance || 'NEUTRAL'} /></td>
                  <td><Badge value={e.is_available === false ? 'UNAVAILABLE' : (e.data_quality_status || 'VALID')} /></td>
                  <td>
                    <button type="button" className="btn btn-sm" onClick={() => onSelectEvidence && onSelectEvidence(e.evidence_id)}>
                      View Details
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={8} className="empty">No evidence records match the current filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="row mt" style={{ justifyContent: 'space-between', fontSize: 12 }}>
          <span className="dim">Page {currentPage} / {totalPages}</span>
          <div className="row" style={{ gap: 6 }}>
            <button type="button" className="btn btn-sm" disabled={currentPage <= 1} onClick={() => onFiltersChange({ ...filters, offset: Math.max(0, (filters.offset || 0) - (filters.limit || 25)) })}>Prev</button>
            <button type="button" className="btn btn-sm" disabled={currentPage >= totalPages} onClick={() => onFiltersChange({ ...filters, offset: (filters.offset || 0) + (filters.limit || 25) })}>Next</button>
          </div>
        </div>
      </div>

      {/* SECTION 6 — ON-DEMAND INDIVIDUAL EVIDENCE DETAILS SIDE DRAWER */}
      {(detailLoading || evDetail) && (
        <div
          role="dialog"
          aria-label="Evidence details"
          style={{
            position: 'fixed', top: 0, right: 0, bottom: 0, width: 'min(480px, 100vw)',
            background: '#0b1220', borderLeft: '1px solid rgba(56,189,248,0.45)',
            zIndex: 60, overflowY: 'auto', padding: 18, boxShadow: '-8px 0 32px rgba(0,0,0,0.55)',
          }}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
            <strong style={{ fontSize: 15 }}>
              {detailLoading ? 'Loading evidence details...' : `Evidence EVD-${evDetail.evidence_id}`}
            </strong>
            <button type="button" className="btn btn-sm" onClick={onCloseDetail}><X size={13} /> Close</button>
          </div>

          {evDetail && (
            <div style={{ fontSize: 12.5, lineHeight: 1.6 }}>
              <div className="grid grid-2" style={{ gap: 8, marginBottom: 12 }}>
                <div><span className="dim">Incident:</span> <strong className="mono">{evDetail.incident_id ? `#${evDetail.incident_id}` : '—'}</strong></div>
                <div><span className="dim">Service:</span> <strong className="mono">{evDetail.service_name || 'unscoped'}</strong></div>
                <div><span className="dim">Source:</span> <span className="mono">{evDetail.external_system}</span></div>
                <div><span className="dim">Type:</span> <Badge value={evDetail.source_type} /></div>
                <div><span className="dim">Observed At:</span> <span className="mono">{fmtTime(evDetail.observed_at)}</span></div>
                <div><span className="dim">Collected At:</span> <span className="mono">{fmtTime(evDetail.collected_at)}</span></div>
                <div><span className="dim">Classification:</span> <Badge value={evDetail.stance || 'NEUTRAL'} /></div>
                <div><span className="dim">Data Quality:</span> <Badge value={selectedDetail.availability_state || evDetail.data_quality_status} /></div>
              </div>

              {evDetail.metric_name && (
                <div className="card" style={{ padding: 10, marginBottom: 10 }}>
                  <div className="card-title"><span>Metric Observation</span></div>
                  <div className="mono">{evDetail.metric_name} = {evDetail.metric_value != null ? `${evDetail.metric_value}${evDetail.unit ? ` ${evDetail.unit}` : ''}` : 'N/A'}</div>
                </div>
              )}

              {evDetail.trace_id && (
                <div className="card" style={{ padding: 10, marginBottom: 10 }}>
                  <div className="card-title">
                    <span>Trace Details</span>
                    {onCorrelateTrace && (
                      <button type="button" className="btn btn-sm" onClick={() => onCorrelateTrace(evDetail.trace_id)}>
                        {traceLoading ? 'Loading...' : 'Load Span Tree'}
                      </button>
                    )}
                  </div>
                  <div className="mono" style={{ fontSize: 11, wordBreak: 'break-all' }}>Trace ID: {evDetail.trace_id}</div>
                  {evDetail.span_id && <div className="mono dim" style={{ fontSize: 11 }}>Span ID: {evDetail.span_id}</div>}
                  {traceCorrelation && traceCorrelation.trace_id === evDetail.trace_id && (
                    <div className="mt" style={{ fontSize: 11 }}>
                      <div className="row" style={{ gap: 8, marginBottom: 4 }}>
                        <span>Tempo: <Badge value={traceCorrelation.tempo_available ? 'UP' : 'UNAVAILABLE'} /></span>
                        <span>Loki: <Badge value={traceCorrelation.loki_available ? 'UP' : 'UNAVAILABLE'} /></span>
                        {traceCorrelation.trace?.is_incomplete && <Badge value="INCOMPLETE" />}
                      </div>
                      {(traceCorrelation.trace?.spans || []).slice(0, 10).map((sp) => (
                        <div key={sp.span_id} className="mono" style={{ paddingLeft: `${(sp.depth || 0) * 12}px` }}>
                          {(sp.depth || 0) > 0 ? '└ ' : ''}{sp.service_name}: {sp.operation_name} ({sp.duration_ms != null ? `${sp.duration_ms.toFixed(1)}ms` : '—'}) {sp.is_error ? 'ERR' : ''}
                        </div>
                      ))}
                      {onCloseTrace && <button type="button" className="btn btn-sm mt" onClick={onCloseTrace}>Hide Spans</button>}
                    </div>
                  )}
                </div>
              )}

              <div className="card" style={{ padding: 10, marginBottom: 12 }}>
                <div className="card-title"><span>Observation Summary (Redacted)</span></div>
                <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{evDetail.summary_redacted}</div>
              </div>

              <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                {evDetail.incident_id && onNavigate && (
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('incidents', evDetail.incident_id)}>
                    <AlertTriangle size={12} /> View Incident
                  </button>
                )}
                {evDetail.incident_id && onNavigate && (
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('rca', evDetail.incident_id)}>
                    <GitBranch size={12} /> View Root Cause
                  </button>
                )}
                {gLinks.dashboard_url && (
                  <a className="btn btn-sm" href={gLinks.dashboard_url} target="_blank" rel="noreferrer">
                    <ExternalLink size={12} /> Open Grafana
                  </a>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
