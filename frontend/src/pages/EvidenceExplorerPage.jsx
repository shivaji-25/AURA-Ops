import React, { useMemo, useState } from 'react';
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import {
  Copy, Download, ExternalLink, FileSearch, GitBranch, RefreshCw, ShieldCheck, Zap,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

const SOURCE_TABS = [
  { id: 'ALL', label: 'All Evidence' },
  { id: 'METRIC', label: 'Metrics' },
  { id: 'LOG', label: 'Logs' },
  { id: 'TRACE', label: 'Traces' },
  { id: 'INVARIANT', label: 'Behavioral Invariants' },
  { id: 'PROBE', label: 'Diagnostic Probes' },
  { id: 'RECOVERY', label: 'Recovery Verification' },
  { id: 'TIMELINE', label: 'Unified Timeline' },
];

const STANCE_COLORS = {
  SUPPORTING: '#22c55e',
  CONTRADICTING: '#ef4444',
  MISSING: '#f59e0b',
  NEUTRAL: '#64748b',
};

export function EvidenceExplorerPage({
  items = [],
  total = 0,
  summary,
  timeline = [],
  recovery = [],
  services = [],
  filters,
  onFiltersChange,
  selectedIncidentId = null,
  selectedDetail = null,
  detailLoading = false,
  traceCorrelation = null,
  traceLoading = false,
  autoRefresh = true,
  backendUnavailable = false,
  lastUpdated = null,
  onToggleAutoRefresh,
  onRefresh,
  onExportCsv,
  onSelectEvidence,
  onCloseDetail,
  onCorrelateTrace,
  onCloseTrace,
  onNavigate,
}) {
  const [activeTab, setActiveTab] = useState('ALL');
  const [copiedText, setCopiedText] = useState('');

  const handleCopy = (val) => {
    if (!val) return;
    try {
      navigator.clipboard?.writeText(String(val));
      setCopiedText(String(val));
      setTimeout(() => setCopiedText(''), 1800);
    } catch {
      // Clipboard API unavailable in non-HTTPS/headless tests
    }
  };

  const handleTabChange = (tabId) => {
    setActiveTab(tabId);
    if (['ALL', 'METRIC', 'LOG', 'TRACE', 'INVARIANT', 'PROBE'].includes(tabId)) {
      onFiltersChange({ ...filters, source_type: tabId, offset: 0 });
    }
  };

  const sourceChartData = useMemo(
    () => Object.entries(summary?.by_source_type || {}).map(([name, value]) => ({ name, value })),
    [summary],
  );
  const stanceChartData = useMemo(
    () => Object.entries(summary?.by_stance || {}).map(([name, value]) => ({ name, value })),
    [summary],
  );
  const qualityChartData = useMemo(
    () => Object.entries(summary?.by_quality || {}).map(([name, value]) => ({ name, value })),
    [summary],
  );
  const serviceChartData = useMemo(
    () => (summary?.by_service || []).slice(0, 8),
    [summary],
  );

  const totalPages = Math.max(1, Math.ceil(total / (filters.limit || 25)));
  const currentPage = Math.floor((filters.offset || 0) / (filters.limit || 25)) + 1;

  const evDetail = selectedDetail?.evidence || null;
  const gLinks = selectedDetail?.grafana_links || {};

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err">
          AURA-Ops backend is temporarily unreachable. Showing last cached evidence state.
        </div>
      )}

      {/* SECTION A — HEADER */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <FileSearch size={18} />
              <strong style={{ fontSize: 16 }}>Evidence Explorer</strong>
              <span className="sim-pill">SIMULATION_ONLY</span>
              {selectedIncidentId && <Badge value={`INC-${selectedIncidentId}`} />}
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Scope: {filters.incident_id ? `Incident #${filters.incident_id}` : 'All Incidents'}
              {' · '}Last Updated: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
              {copiedText && <span style={{ color: '#22c55e', marginLeft: 8 }}>Copied: {copiedText.slice(0, 14)}</span>}
            </div>
          </div>
          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <label className="row dim" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input type="checkbox" checked={autoRefresh} onChange={onToggleAutoRefresh} />
              Auto-refresh
            </label>
            <button className="btn btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            {onExportCsv && (
              <button className="btn btn-sm" onClick={onExportCsv}><Download size={12} /> Export CSV</button>
            )}
            {selectedIncidentId && onNavigate && (
              <>
                <button className="btn btn-sm" onClick={() => onNavigate('rca', selectedIncidentId)}><GitBranch size={12} /> RCA</button>
                <button className="btn btn-sm" onClick={() => onNavigate('diagnostics', selectedIncidentId)}><Zap size={12} /> Diagnostics</button>
                <button className="btn btn-sm" onClick={() => onNavigate('invariants', selectedIncidentId)}><ShieldCheck size={12} /> Invariants</button>
              </>
            )}
          </div>
        </div>
      </div>

      {/* SECTION B — SUMMARY KPI CARDS */}
      <div className="grid grid-4 mt">
        <div className="card"><div className="card-title">Total Evidence</div><div className="kpi-val">{summary?.total ?? '—'}</div><div className="dim" style={{ fontSize: 11 }}>{summary?.available_count ?? 0} available</div></div>
        <div className="card"><div className="card-title">Metric Evidence</div><div className="kpi-val">{summary?.metric_count ?? 0}</div><div className="dim" style={{ fontSize: 11 }}>Prometheus</div></div>
        <div className="card"><div className="card-title">Log Evidence</div><div className="kpi-val">{summary?.log_count ?? 0}</div><div className="dim" style={{ fontSize: 11 }}>Redacted Loki refs</div></div>
        <div className="card"><div className="card-title">Trace Evidence</div><div className="kpi-val">{summary?.trace_count ?? 0}</div><div className="dim" style={{ fontSize: 11 }}>{summary?.with_trace_id_count ?? 0} with trace_id</div></div>
        <div className="card"><div className="card-title">Behavioral Evidence</div><div className="kpi-val">{summary?.invariant_count ?? 0}</div><div className="dim" style={{ fontSize: 11 }}>INV-01–INV-11</div></div>
        <div className="card"><div className="card-title">Diagnostic Probes</div><div className="kpi-val">{summary?.probe_count ?? 0}</div><div className="dim" style={{ fontSize: 11 }}>Active Observability</div></div>
        <div className="card"><div className="card-title">Supporting</div><div className="kpi-val" style={{ color: '#22c55e' }}>{summary?.supporting_count ?? 0}</div><div className="dim" style={{ fontSize: 11 }}>Persisted stance</div></div>
        <div className="card"><div className="card-title">Contradicting / Unavail.</div><div className="kpi-val" style={{ color: '#ef4444' }}>{summary?.contradicting_count ?? 0} <span className="dim" style={{ fontSize: 14 }}>/ {summary?.unavailable_count ?? 0}</span></div><div className="dim" style={{ fontSize: 11 }}>Missing reqs tracked in RCA</div></div>
      </div>

      {/* SECTION C — ADVANCED FILTER PANEL */}
      <div className="card mt">
        <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <input
            type="text"
            placeholder="Search ID, metric, summary, trace..."
            value={filters.q || ''}
            onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
            style={{ padding: '5px 8px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', minWidth: 200 }}
          />
          <input
            type="text"
            placeholder="Incident ID"
            value={filters.incident_id || ''}
            onChange={(e) => onFiltersChange({ ...filters, incident_id: e.target.value.replace(/\D/g, ''), offset: 0 })}
            style={{ padding: '5px 8px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', width: 100 }}
          />
          <select value={filters.service_id || ''} onChange={(e) => onFiltersChange({ ...filters, service_id: e.target.value, offset: 0 })}>
            <option value="">All Services</option>
            {services.map((s) => <option key={s.service_id} value={s.service_id}>{s.name}</option>)}
          </select>
          <select value={filters.external_system || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, external_system: e.target.value, offset: 0 })}>
            <option value="ALL">All Systems</option>
            <option value="PROMETHEUS">PROMETHEUS</option>
            <option value="LOKI">LOKI</option>
            <option value="TEMPO">TEMPO</option>
            <option value="MYSQL_RO">MYSQL_RO</option>
            <option value="HTTP_PROBE">HTTP_PROBE</option>
            <option value="INTERNAL">INTERNAL</option>
          </select>
          <select value={filters.stance || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, stance: e.target.value, offset: 0 })}>
            <option value="ALL">All Classifications</option>
            <option value="SUPPORTING">SUPPORTING</option>
            <option value="CONTRADICTING">CONTRADICTING</option>
            <option value="MISSING">MISSING</option>
            <option value="NEUTRAL">NEUTRAL</option>
          </select>
          <select value={filters.data_quality_status || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, data_quality_status: e.target.value, offset: 0 })}>
            <option value="ALL">All Quality</option>
            <option value="VALID">VALID</option>
            <option value="MISSING">MISSING</option>
            <option value="UNAVAILABLE">UNAVAILABLE</option>
            <option value="STALE">STALE</option>
          </select>
          <select value={filters.range || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, range: e.target.value, offset: 0 })}>
            <option value="ALL">All Time</option>
            <option value="15m">Last 15m</option>
            <option value="30m">Last 30m</option>
            <option value="1h">Last 1h</option>
            <option value="6h">Last 6h</option>
            <option value="24h">Last 24h</option>
            <option value="7d">Last 7d</option>
          </select>
          <button
            className="btn btn-sm"
            onClick={() => {
              setActiveTab('ALL');
              onFiltersChange({
                q: '', incident_id: '', service_id: '', source_type: 'ALL', external_system: 'ALL',
                stance: 'ALL', data_quality_status: 'ALL', trace_id: '', range: 'ALL',
                sort_by: 'observed_at', sort_dir: 'desc', limit: 25, offset: 0,
              });
            }}
          >
            Clear Filters
          </button>
        </div>

        {/* SECTION D — SOURCE TABS */}
        <div className="row mt" style={{ gap: 6, flexWrap: 'wrap' }}>
          {SOURCE_TABS.map((t) => (
            <button
              key={t.id}
              className={`btn btn-sm ${activeTab === t.id ? 'btn-primary' : ''}`}
              onClick={() => handleTabChange(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* SECTION E — EVIDENCE TABLE / RECOVERY / UNIFIED TIMELINE */}
      {activeTab === 'TIMELINE' ? (
        <div className="card mt">
          <div className="card-title"><span>Unified Investigation Timeline ({timeline.length} events)</span></div>
          <div className="dim" style={{ fontSize: 11, marginBottom: 8 }}>Ordered by original observation timestamp across evidence, anomalies, invariants, probes, RCA runs, and simulated recovery verifications. Chronological order does NOT prove causation.</div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Observed</th><th>Kind</th><th>ID</th><th>Inc</th><th>Service</th><th>Source</th><th>Status</th><th>Summary</th></tr></thead>
              <tbody>
                {timeline.map((ev) => (
                  <tr key={`${ev.kind}-${ev.id}`}>
                    <td className="dim">{fmtTime(ev.observed_at)}</td>
                    <td className="mono" style={{ fontSize: 11 }}>{ev.kind}</td>
                    <td className="mono">{ev.id}</td>
                    <td className="mono">{ev.incident_id ? `#${ev.incident_id}` : '—'}</td>
                    <td className="mono">{ev.service_name || '—'}</td>
                    <td className="mono" style={{ fontSize: 11 }}>{ev.source}</td>
                    <td><Badge value={ev.status} /></td>
                    <td style={{ fontSize: 12 }}>{ev.summary}</td>
                  </tr>
                ))}
                {timeline.length === 0 && <tr><td colSpan={8} className="empty">No timeline events found.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      ) : activeTab === 'RECOVERY' ? (
        <div className="card mt">
          <div className="card-title"><span>Recovery Verification Evidence ({recovery.length})</span><span className="sim-pill">SIMULATION_ONLY</span></div>
          <div className="dim" style={{ fontSize: 11, marginBottom: 8 }}>All rows below are strictly simulated verifications and NEVER prove a real CineBook container recovered.</div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Verif ID</th><th>Incident</th><th>Execution</th><th>Scenario</th><th>Mode</th><th>Result</th><th>Summary</th><th>Verified At</th></tr></thead>
              <tbody>
                {recovery.map((r) => (
                  <tr key={r.verification_id}>
                    <td className="mono">VER-{r.verification_id}</td>
                    <td className="mono">#{r.incident_id}</td>
                    <td className="mono">{r.execution_uid}</td>
                    <td className="mono" style={{ fontSize: 11 }}>{r.scenario}</td>
                    <td><Badge value={r.execution_mode} /></td>
                    <td><Badge value={r.verification_status} /></td>
                    <td style={{ fontSize: 12 }}>{r.summary}</td>
                    <td className="dim">{fmtTime(r.verified_at)}</td>
                  </tr>
                ))}
                {recovery.length === 0 && <tr><td colSpan={8} className="empty">No simulated recovery verification records found.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="card mt">
          <div className="card-title"><span>Evidence References ({total} matching)</span></div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th><th>Observed</th><th>Service</th><th>Inc</th><th>Source</th><th>System</th>
                  <th>Summary (Redacted)</th><th>Value</th><th>Classification</th><th>Quality</th><th>Trace</th><th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((e) => (
                  <tr key={e.evidence_id}>
                    <td className="mono">EVD-{e.evidence_id}</td>
                    <td className="dim">{fmtTime(e.observed_at)}</td>
                    <td className="mono">{e.service_name || e.service_id || '—'}</td>
                    <td className="mono">{e.incident_id ? `#${e.incident_id}` : '—'}</td>
                    <td><Badge value={e.source_type} /></td>
                    <td className="mono" style={{ fontSize: 11 }}>{e.external_system}</td>
                    <td style={{ maxWidth: 280 }}>{e.summary_redacted}</td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {e.metric_value != null ? `${e.metric_value}${e.unit ? ` ${e.unit}` : ''}` : '—'}
                    </td>
                    <td><Badge value={e.stance} /></td>
                    <td><Badge value={e.is_available ? e.data_quality_status : 'UNAVAILABLE'} /></td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {e.trace_id ? (
                        <button className="btn btn-sm" onClick={() => onCorrelateTrace && onCorrelateTrace(e.trace_id)}>
                          {e.trace_id.slice(0, 8)}…
                        </button>
                      ) : '—'}
                    </td>
                    <td>
                      <div className="row" style={{ gap: 4 }}>
                        <button className="btn btn-sm" onClick={() => onSelectEvidence && onSelectEvidence(e.evidence_id)}>Details</button>
                        {e.incident_id && onNavigate && (
                          <button className="btn btn-sm" onClick={() => onNavigate('rca', e.incident_id)}>RCA</button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {items.length === 0 && <tr><td colSpan={12} className="empty">No evidence records match the current filters.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="row mt" style={{ justifyContent: 'space-between', fontSize: 12 }}>
            <span className="dim">Page {currentPage} / {totalPages}</span>
            <div className="row" style={{ gap: 6 }}>
              <button className="btn btn-sm" disabled={currentPage <= 1} onClick={() => onFiltersChange({ ...filters, offset: Math.max(0, (filters.offset || 0) - (filters.limit || 25)) })}>Prev</button>
              <button className="btn btn-sm" disabled={currentPage >= totalPages} onClick={() => onFiltersChange({ ...filters, offset: (filters.offset || 0) + (filters.limit || 25) })}>Next</button>
            </div>
          </div>
        </div>
      )}

      {/* SECTION F — EVIDENCE DETAILS DRAWER */}
      {(detailLoading || evDetail) && (
        <div className="card mt" style={{ borderColor: '#38bdf8' }}>
          <div className="card-title">
            <span>{detailLoading ? 'Loading evidence details...' : `Evidence EVD-${evDetail.evidence_id} Details`}</span>
            <button className="btn btn-sm" onClick={onCloseDetail}>Close</button>
          </div>
          {evDetail && (
            <div style={{ fontSize: 12.5 }}>
              <div className="grid grid-2" style={{ gap: 10 }}>
                <div><span className="dim">Source / System:</span> <Badge value={evDetail.source_type} /> <span className="mono">{evDetail.external_system}</span></div>
                <div><span className="dim">Service:</span> <strong className="mono">{evDetail.service_name || 'unscoped'}</strong></div>
                <div><span className="dim">Incident:</span> <strong className="mono">{evDetail.incident_id ? `#${evDetail.incident_id}` : '—'}</strong></div>
                <div><span className="dim">Classification / Quality:</span> <Badge value={evDetail.stance} /> <Badge value={selectedDetail.availability_state} /></div>
                <div><span className="dim">Observed At:</span> <span className="mono">{fmtTime(evDetail.observed_at)}</span></div>
                <div><span className="dim">Collected At:</span> <span className="mono">{fmtTime(evDetail.collected_at)}</span></div>
                <div><span className="dim">Metric:</span> <span className="mono">{evDetail.metric_name || '—'} {evDetail.metric_value != null ? `= ${evDetail.metric_value} ${evDetail.unit || ''}` : ''}</span></div>
                <div className="row" style={{ gap: 6 }}>
                  <span className="dim">Trace ID:</span> <span className="mono">{evDetail.trace_id || '—'}</span>
                  {evDetail.trace_id && (
                    <button className="btn btn-sm" onClick={() => handleCopy(evDetail.trace_id)}><Copy size={11} /> Copy</button>
                  )}
                </div>
              </div>
              <div className="mt"><strong>Redacted Summary:</strong> <div>{evDetail.summary_redacted}</div></div>
              <div className="row mt" style={{ gap: 8, flexWrap: 'wrap' }}>
                {gLinks.dashboard_url && <a className="btn btn-sm" href={gLinks.dashboard_url} target="_blank" rel="noreferrer"><ExternalLink size={12} /> Open Grafana</a>}
                {gLinks.loki_logs_url && <a className="btn btn-sm" href={gLinks.loki_logs_url} target="_blank" rel="noreferrer"><ExternalLink size={12} /> Loki Explore</a>}
                {gLinks.tempo_trace_url && <a className="btn btn-sm" href={gLinks.tempo_trace_url} target="_blank" rel="noreferrer"><ExternalLink size={12} /> Tempo Trace</a>}
                {evDetail.trace_id && onCorrelateTrace && (
                  <button className="btn btn-sm btn-primary" onClick={() => onCorrelateTrace(evDetail.trace_id)}>Correlate Trace &amp; Logs</button>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TRACE CORRELATION PANEL */}
      {(traceLoading || traceCorrelation) && (
        <div className="card mt" style={{ borderColor: '#22c55e' }}>
          <div className="card-title">
            <span>{traceLoading ? 'Correlating trace, spans & logs...' : `Trace Correlation — ${traceCorrelation.trace_id}`}</span>
            <button className="btn btn-sm" onClick={onCloseTrace}>Close</button>
          </div>
          {traceCorrelation && (
            <div style={{ fontSize: 12 }}>
              <div className="row" style={{ gap: 12, marginBottom: 8, flexWrap: 'wrap' }}>
                <span>Tempo: <Badge value={traceCorrelation.tempo_available ? 'UP' : 'UNAVAILABLE'} /></span>
                <span>Loki: <Badge value={traceCorrelation.loki_available ? 'UP' : 'UNAVAILABLE'} /></span>
                <span>DB Evidence: <strong className="mono">{traceCorrelation.evidence_count}</strong></span>
                <span>Correlated Logs: <strong className="mono">{(traceCorrelation.correlated_logs || []).length}</strong></span>
              </div>
              {traceCorrelation.trace?.spans?.length > 0 && (
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Span ID</th><th>Service</th><th>Operation</th><th>Duration (ms)</th><th>Error</th></tr></thead>
                    <tbody>
                      {traceCorrelation.trace.spans.map((sp) => (
                        <tr key={sp.span_id}>
                          <td className="mono">{sp.span_id}</td>
                          <td className="mono">{sp.service_name}</td>
                          <td className="mono">{sp.operation_name}</td>
                          <td className="mono">{sp.duration_ms != null ? sp.duration_ms.toFixed(2) : '—'}</td>
                          <td>{sp.is_error ? <Badge value="FAILED" /> : <Badge value="OK" />}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {(traceCorrelation.correlated_logs || []).length > 0 && (
                <div className="mt">
                  <strong>Correlated Redacted Logs</strong>
                  <ul>
                    {traceCorrelation.correlated_logs.slice(0, 10).map((lg, idx) => (
                      <li key={idx} className="mono" style={{ fontSize: 11 }}>{fmtTime(lg.observed_at)} [{lg.service}] {lg.summary_redacted}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* SECTION G — ANALYTICS CHARTS */}
      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title"><span>Evidence by Source (n={summary?.total ?? 0})</span></div>
          <div style={{ width: '100%', height: 220 }}>
            <ResponsiveContainer>
              <BarChart data={sourceChartData}>
                <CartesianGrid stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                <Bar dataKey="value" fill="#38bdf8" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-title"><span>Classification Distribution (n={summary?.total ?? 0})</span></div>
          <div style={{ width: '100%', height: 220 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie data={stanceChartData} dataKey="value" nameKey="name" outerRadius={72} label>
                  {stanceChartData.map((entry) => (
                    <Cell key={entry.name} fill={STANCE_COLORS[entry.name] || '#64748b'} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-title"><span>Evidence by Service</span></div>
          <div style={{ width: '100%', height: 210 }}>
            <ResponsiveContainer>
              <BarChart data={serviceChartData}>
                <CartesianGrid stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
                <XAxis dataKey="service_name" stroke="#94a3b8" fontSize={10} />
                <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                <Bar dataKey="count" fill="#a855f7" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-title"><span>Data Quality Distribution</span></div>
          <div style={{ width: '100%', height: 210 }}>
            <ResponsiveContainer>
              <BarChart data={qualityChartData}>
                <CartesianGrid stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                <Bar dataKey="value" fill="#22c55e" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
