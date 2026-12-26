import React, { useState } from 'react';
import {
  Activity, AlertTriangle, ArrowUpDown, CheckCircle2, Clock, Download, ExternalLink,
  RefreshCw, RotateCcw, Search, ShieldAlert, XCircle,
} from 'lucide-react';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

const DETAIL_TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'timeline', label: 'Timeline' },
  { id: 'anomalies', label: 'Anomalies' },
  { id: 'metrics', label: 'Metrics' },
  { id: 'logs', label: 'Logs' },
  { id: 'traces', label: 'Traces' },
  { id: 'evidence', label: 'Evidence' },
  { id: 'rca', label: 'RCA' },
  { id: 'diagnostics', label: 'Diagnostics' },
  { id: 'invariants', label: 'Invariants' },
  { id: 'recommendations', label: 'Recommendations' },
  { id: 'verification', label: 'Verification' },
  { id: 'audit', label: 'Audit' },
];

const SEV_COLOR = { CRITICAL: '#ef4444', HIGH: '#f97316', MEDIUM: '#f59e0b', LOW: '#38bdf8' };

function fmtDuration(sec) {
  if (sec == null) return 'N/A';
  if (sec < 60) return `${Math.round(sec)}s`;
  if (sec < 3600) return `${Math.floor(sec / 60)}m ${Math.round(sec % 60)}s`;
  return `${Math.floor(sec / 3600)}h ${Math.floor((sec % 3600) / 60)}m`;
}

function MiniBarChart({ title, data, xKey = 'name', yKey = 'value', color = '#38bdf8', colorMap = null }) {
  return (
    <div className="card">
      <div className="card-title"><span>{title}</span></div>
      {!data || data.length === 0 ? (
        <div className="empty" style={{ height: 150, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>No data in selected range</div>
      ) : (
        <div style={{ width: '100%', height: 150 }}>
          <ResponsiveContainer>
            <BarChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey={xKey} tick={{ fontSize: 10 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={34} />
              <Tooltip />
              <Bar dataKey={yKey} fill={color} radius={[4, 4, 0, 0]}>
                {colorMap && data.map((d, i) => (
                  <Cell key={i} fill={colorMap[d[xKey]] || color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function IncidentMonitoringPage({
  items = [],
  total = 0,
  summary = null,
  services = [],
  filters = {},
  onFiltersChange,
  selectedDetail = null,
  detailLoading = false,
  incidentTelemetry = null,
  telemetryLoading = false,
  onLoadTelemetry,
  selectedIncidentId = null,
  userRole = 'VIEWER',
  autoRefresh = true,
  backendUnavailable = false,
  lastUpdated = null,
  onToggleAutoRefresh,
  onRefresh,
  onExportCsv,
  onSelectIncident,
  onCloseDetail,
  onTransitionStatus,
  onNavigateModule,
  onOpenService,
}) {
  const [detailTab, setDetailTab] = useState('overview');
  const [rationale, setRationale] = useState('');
  const [busyTransition, setBusyTransition] = useState(false);

  const canOperate = ['OPERATOR', 'APPROVER', 'ADMIN'].includes(String(userRole).toUpperCase());
  const limit = filters.limit || 25;
  const offset = filters.offset || 0;
  const pageNo = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  const sevChart = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((k) => ({
    name: k,
    value: summary?.by_severity?.[k] || 0,
  }));
  const srcChart = Object.entries(summary?.by_source || {}).map(([name, value]) => ({ name, value }));
  const svcChart = (summary?.by_service || []).slice(0, 7).map((s) => ({
    name: String(s.service_name || '').replace('-service', ''),
    value: s.count,
  }));

  const toggleSort = (col) => {
    if (filters.sort_by === col) {
      onFiltersChange({ ...filters, sort_dir: filters.sort_dir === 'asc' ? 'desc' : 'asc', offset: 0 });
    } else {
      onFiltersChange({ ...filters, sort_by: col, sort_dir: col === 'started_at' || col === 'updated_at' ? 'desc' : 'asc', offset: 0 });
    }
  };

  const resetFilters = () => onFiltersChange({
    status: 'ALL', severity: 'ALL', primary_service_id: '', source: 'ALL', q: '', range: 'ALL',
    custom_start: '', custom_end: '', sort_by: 'started_at', sort_dir: 'desc', limit: 25, offset: 0,
  });

  const handleTransition = async (incId, targetStatus) => {
    if (!onTransitionStatus) return;
    setBusyTransition(true);
    try {
      await onTransitionStatus(incId, targetStatus, rationale.trim() || `Transitioned to ${targetStatus} via Incident Monitoring`);
      setRationale('');
    } finally {
      setBusyTransition(false);
    }
  };

  const detailInc = selectedDetail?.incident;

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          Backend connection lost — unable to load live incident updates. Showing last received data.
        </div>
      )}

      {/* SECTION A — HEADER */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>Incident Monitoring</span>
              <Badge value="SIMULATION_ONLY" />
              <Badge
                value={backendUnavailable ? 'DOWN' : (autoRefresh ? 'UP' : 'UNKNOWN')}
                label={backendUnavailable ? 'BACKEND UNREACHABLE' : (autoRefresh ? 'LIVE 5s' : 'PAUSED')}
              />
            </div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Updated: {lastUpdated ? fmtTime(lastUpdated) : '—'} • Full-dataset counts (non-truncated)
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <select
              className="input"
              aria-label="Incident date range"
              value={filters.range || 'ALL'}
              onChange={(e) => onFiltersChange({ ...filters, range: e.target.value, offset: 0 })}
            >
              <option value="ALL">All Time</option>
              <option value="15m">Last 15m</option>
              <option value="1h">Last 1h</option>
              <option value="6h">Last 6h</option>
              <option value="24h">Last 24h</option>
              <option value="7d">Last 7d</option>
              <option value="custom">Custom Range</option>
            </select>
            {filters.range === 'custom' && (
              <>
                <input
                  type="datetime-local"
                  className="input"
                  aria-label="Custom start time"
                  value={filters.custom_start || ''}
                  onChange={(e) => onFiltersChange({ ...filters, custom_start: e.target.value, offset: 0 })}
                />
                <input
                  type="datetime-local"
                  className="input"
                  aria-label="Custom end time"
                  value={filters.custom_end || ''}
                  onChange={(e) => onFiltersChange({ ...filters, custom_end: e.target.value, offset: 0 })}
                />
              </>
            )}
            {onToggleAutoRefresh && (
              <button className="btn btn-sm" onClick={onToggleAutoRefresh}>
                Auto: {autoRefresh ? '5s ON' : 'OFF'}
              </button>
            )}
            <button className="btn btn-primary btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            {onExportCsv && (
              <button className="btn btn-sm" onClick={onExportCsv}><Download size={12} /> Export CSV</button>
            )}
          </div>
        </div>
      </div>

      {/* SECTION B — 6 SUMMARY KPI CARDS */}
      <div className="grid grid-4" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))' }}>
        <div className="card"><div className="card-title"><span>Total Incidents</span><AlertTriangle size={15} color="#38bdf8" /></div><div className="kpi-val">{summary?.total ?? total}</div></div>
        <div className="card"><div className="card-title"><span>Open / Active</span><ShieldAlert size={15} color="#f59e0b" /></div><div className="kpi-val" style={{ color: '#f59e0b' }}>{summary?.open ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Critical</span><XCircle size={15} color="#ef4444" /></div><div className="kpi-val" style={{ color: '#ef4444' }}>{summary?.critical ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Investigating</span><Activity size={15} color="#a78bfa" /></div><div className="kpi-val" style={{ color: '#a78bfa' }}>{summary?.investigating ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Resolved</span><CheckCircle2 size={15} color="#22c55e" /></div><div className="kpi-val" style={{ color: '#22c55e' }}>{summary?.resolved ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>MTTR</span><Clock size={15} color="#38bdf8" /></div><div className="kpi-val">{summary?.mttr_seconds != null ? fmtDuration(summary.mttr_seconds) : 'N/A'}</div><div className="kpi-sub">Resolved incidents only</div></div>
      </div>

      {/* SECTION C — 6 CHARTS */}
      <div className="grid grid-3 mt">
        <div className="card">
          <div className="card-title"><span>Incident Trend</span></div>
          {!summary?.trend?.length ? (
            <div className="empty" style={{ height: 150, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>No trend data</div>
          ) : (
            <div style={{ width: '100%', height: 150 }}>
              <ResponsiveContainer>
                <AreaChart data={summary.trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="bucket" tick={{ fontSize: 9 }} tickFormatter={(v) => String(v).slice(11)} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={34} />
                  <Tooltip />
                  <Area type="monotone" dataKey="total" name="Total" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.18} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
        <MiniBarChart title="Severity Distribution" data={sevChart} colorMap={SEV_COLOR} />
        <MiniBarChart title="Incidents by Service" data={svcChart} color="#a78bfa" />
        <MiniBarChart title="Open vs Resolved" data={summary?.open_vs_resolved || []} colorMap={{ 'Open / Active': '#f59e0b', 'Resolved / Closed': '#22c55e' }} />
        <MiniBarChart title="Incident Source" data={srcChart} color="#38bdf8" />
        <div className="card">
          <div className="card-title"><span>Resolution Duration Trend</span></div>
          {!summary?.resolution_trend?.length ? (
            <div className="empty" style={{ height: 150, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>No resolved incidents yet (N/A)</div>
          ) : (
            <div style={{ width: '100%', height: 150 }}>
              <ResponsiveContainer>
                <AreaChart data={summary.resolution_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="ts" tick={{ fontSize: 9 }} />
                  <YAxis tick={{ fontSize: 10 }} width={38} />
                  <Tooltip />
                  <Area type="monotone" dataKey="duration_sec" name="Seconds" stroke="#22c55e" fill="#22c55e" fillOpacity={0.18} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* SECTION D — FILTERS & PAGINATED TABLE */}
      <div className="card mt">
        <div className="card-title">
          <span>Incidents ({total} matching)</span>
          <span className="dim mono" style={{ fontSize: 11 }}>Page {pageNo} / {totalPages}</span>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
            <Search size={13} style={{ position: 'absolute', left: 8, color: 'var(--text-dim)' }} />
            <input
              className="input"
              style={{ paddingLeft: 26 }}
              placeholder="Search ID, key, or title..."
              value={filters.q || ''}
              onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
            />
          </div>
          <select
            className="input"
            aria-label="Service filter"
            value={filters.primary_service_id || ''}
            onChange={(e) => onFiltersChange({ ...filters, primary_service_id: e.target.value, offset: 0 })}
          >
            <option value="">All Services</option>
            {services.map((s) => (
              <option key={s.service_id} value={String(s.service_id)}>{s.name}</option>
            ))}
          </select>
          <select
            className="input"
            aria-label="Severity filter"
            value={filters.severity || 'ALL'}
            onChange={(e) => onFiltersChange({ ...filters, severity: e.target.value, offset: 0 })}
          >
            <option value="ALL">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select
            className="input"
            aria-label="Status filter"
            value={filters.status || 'ALL'}
            onChange={(e) => onFiltersChange({ ...filters, status: e.target.value, offset: 0 })}
          >
            <option value="ALL">All Statuses</option>
            <option value="ACTIVE">All Active</option>
            <option value="OPEN">OPEN</option>
            <option value="INVESTIGATING">INVESTIGATING</option>
            <option value="AWAITING_APPROVAL">AWAITING_APPROVAL</option>
            <option value="ESCALATED">ESCALATED</option>
            <option value="RESOLVED">RESOLVED</option>
            <option value="CLOSED">CLOSED</option>
          </select>
          <select
            className="input"
            aria-label="Source filter"
            value={filters.source || 'ALL'}
            onChange={(e) => onFiltersChange({ ...filters, source: e.target.value, offset: 0 })}
          >
            <option value="ALL">All Sources</option>
            <option value="AUTO_DETECTED">AUTO_DETECTED</option>
            <option value="MANUAL_TEST">MANUAL_TEST</option>
            <option value="MANUAL_OPERATOR">MANUAL_OPERATOR</option>
          </select>
          <button className="btn btn-sm" onClick={resetFilters}><RotateCcw size={12} /> Clear Filters</button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th><button className="btn btn-sm" onClick={() => toggleSort('incident_id')}>ID <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('title')}>Title <ArrowUpDown size={10} /></button></th>
                <th>Service</th><th>Category</th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('severity')}>Severity <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('status')}>Status <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('source')}>Source <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('started_at')}>Created <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('updated_at')}>Last Observed <ArrowUpDown size={10} /></button></th>
                <th>Duration</th><th>Evidence</th><th>RCA</th><th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((inc) => (
                <tr key={inc.incident_id} style={inc.incident_id === selectedIncidentId ? { background: 'var(--accent-soft)' } : undefined}>
                  <td className="mono">#{inc.incident_id}</td>
                  <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={inc.title}>{inc.title}</td>
                  <td className="mono">{inc.service_name || (inc.primary_service_id ? `#${inc.primary_service_id}` : '—')}</td>
                  <td className="mono dim" style={{ fontSize: 11 }}>{inc.category || 'OPERATIONAL'}</td>
                  <td><Badge value={inc.severity} /></td>
                  <td><Badge value={inc.status} /></td>
                  <td><Badge value={inc.source} /></td>
                  <td className="dim">{fmtTime(inc.started_at)}</td>
                  <td className="dim">{fmtTime(inc.updated_at || inc.started_at)}</td>
                  <td className="mono">{fmtDuration(inc.duration_seconds)}</td>
                  <td className="mono">{inc.evidence_count ?? 0}</td>
                  <td>{inc.has_rca ? <Badge value="PASSED" label="YES" /> : <Badge value="NEUTRAL" label="NO" />}</td>
                  <td>
                    <button
                      className="btn btn-sm btn-primary"
                      onClick={() => {
                        setDetailTab('overview');
                        onSelectIncident && onSelectIncident(inc.incident_id);
                      }}
                    >
                      View Details
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={13} className="empty">No incidents match the selected filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10 }}>
          <span className="dim" style={{ fontSize: 12 }}>
            Showing {items.length === 0 ? 0 : offset + 1}–{offset + items.length} of {total}
          </span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button className="btn btn-sm" disabled={offset <= 0} onClick={() => onFiltersChange({ ...filters, offset: Math.max(0, offset - limit) })}>Prev</button>
            <button className="btn btn-sm" disabled={offset + limit >= total} onClick={() => onFiltersChange({ ...filters, offset: offset + limit })}>Next</button>
          </div>
        </div>
      </div>

      {/* SECTION E — 13-TAB INCIDENT DETAILS */}
      {(detailLoading || detailInc) && (
        <div className="card mt" style={{ borderColor: '#38bdf8' }}>
          <div className="card-title">
            <span>{detailInc ? `Incident #${detailInc.incident_id} — ${detailInc.incident_key}` : 'Loading Incident Details...'}</span>
            <div style={{ display: 'flex', gap: 6 }}>
              {selectedDetail?.grafana_url && (
                <a className="btn btn-sm" href={selectedDetail.grafana_url} target="_blank" rel="noreferrer">
                  Open Grafana <ExternalLink size={12} />
                </a>
              )}
              {onCloseDetail && <button className="btn btn-sm" onClick={onCloseDetail}>Close</button>}
            </div>
          </div>

          {detailLoading ? (
            <div className="dim">Loading incident timeline, evidence, RCA, diagnostics, and audit history...</div>
          ) : (
            <>
              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', marginBottom: 12 }}>
                {DETAIL_TABS.map((t) => (
                  <button
                    key={t.id}
                    className={`btn btn-sm ${detailTab === t.id ? 'btn-primary' : ''}`}
                    onClick={() => {
                      setDetailTab(t.id);
                      if (['metrics', 'logs', 'traces'].includes(t.id) && onLoadTelemetry && detailInc?.incident_id) {
                        onLoadTelemetry(detailInc.incident_id);
                      }
                    }}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              {detailTab === 'overview' && (
                <div>
                  <div className="grid grid-3" style={{ marginBottom: 12 }}>
                    <div><strong>Title:</strong> {detailInc.title}</div>
                    <div><strong>Service:</strong> <span className="mono">{detailInc.service_name || 'Unassigned'}</span></div>
                    <div><strong>Status:</strong> <Badge value={detailInc.status} /></div>
                    <div><strong>Severity:</strong> <Badge value={detailInc.severity} /></div>
                    <div><strong>Source:</strong> <Badge value={detailInc.source} /></div>
                    <div><strong>Category:</strong> <span className="mono">{detailInc.category}</span></div>
                    <div><strong>Started:</strong> {fmtTime(detailInc.started_at)}</div>
                    <div><strong>Resolved:</strong> {detailInc.resolved_at ? fmtTime(detailInc.resolved_at) : '—'}</div>
                    <div><strong>Created By:</strong> <span className="mono">{detailInc.created_by}</span></div>
                    {detailInc.description && (
                      <div style={{ gridColumn: '1 / -1' }}><strong>Description:</strong> <span className="dim">{detailInc.description}</span></div>
                    )}
                  </div>
                  {canOperate && (detailInc.allowed_transitions || []).length > 0 && (
                    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', paddingTop: 10, borderTop: '1px solid var(--border)' }}>
                      <input
                        className="input"
                        placeholder="Transition rationale..."
                        value={rationale}
                        onChange={(e) => setRationale(e.target.value)}
                      />
                      {detailInc.allowed_transitions.map((st) => (
                        <button
                          key={st}
                          className="btn btn-sm"
                          disabled={busyTransition}
                          onClick={() => handleTransition(detailInc.incident_id, st)}
                        >
                          Mark {st}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {detailTab === 'timeline' && (
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Summary</th></tr></thead>
                    <tbody>
                      {(selectedDetail.timeline || []).map((ev, idx) => (
                        <tr key={idx}>
                          <td className="dim">{fmtTime(ev.ts)}</td>
                          <td><Badge value={ev.type} /></td>
                          <td className="mono">{ev.actor}</td>
                          <td>{ev.summary}</td>
                        </tr>
                      ))}
                      {(selectedDetail.timeline || []).length === 0 && <tr><td colSpan={4} className="empty">No timeline events recorded.</td></tr>}
                    </tbody>
                  </table>
                </div>
              )}

              {detailTab === 'anomalies' && (
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>ID</th><th>Detector</th><th>Metric</th><th>Observed</th><th>Baseline</th><th>Severity</th><th>Time</th></tr></thead>
                    <tbody>
                      {(selectedDetail.anomalies || []).map((a) => (
                        <tr key={a.anomaly_id}>
                          <td className="mono">#{a.anomaly_id}</td>
                          <td><Badge value={a.detector_name} /></td>
                          <td className="mono">{a.metric_or_event_key}</td>
                          <td className="mono">{a.observed_value ?? 'N/A'}</td>
                          <td className="mono">{a.baseline_value ?? 'N/A'}</td>
                          <td><Badge value={a.severity} /></td>
                          <td className="dim">{fmtTime(a.detected_at)}</td>
                        </tr>
                      ))}
                      {(selectedDetail.anomalies || []).length === 0 && <tr><td colSpan={7} className="empty">No linked anomalies.</td></tr>}
                    </tbody>
                  </table>
                </div>
              )}

              {detailTab === 'metrics' && (
                <div>
                  {telemetryLoading ? (
                    <div className="dim">Loading Prometheus metrics for {detailInc.service_name}...</div>
                  ) : !incidentTelemetry?.metrics?.source_available ? (
                    <div className="empty">Prometheus metrics unavailable or no exporter for {detailInc.service_name || 'this service'}.</div>
                  ) : (
                    <div className="grid grid-3" style={{ marginBottom: 10 }}>
                      <div className="card" style={{ background: 'var(--bg-elev)' }}><div className="dim">CPU</div><div className="mono" style={{ fontSize: 18 }}>{incidentTelemetry.metrics.values?.cpu_pct != null ? `${incidentTelemetry.metrics.values.cpu_pct}%` : 'N/A'}</div></div>
                      <div className="card" style={{ background: 'var(--bg-elev)' }}><div className="dim">JVM Heap</div><div className="mono" style={{ fontSize: 18 }}>{incidentTelemetry.metrics.values?.heap_mb != null ? `${incidentTelemetry.metrics.values.heap_mb} MB` : 'N/A'}</div></div>
                      <div className="card" style={{ background: 'var(--bg-elev)' }}><div className="dim">Req/s</div><div className="mono" style={{ fontSize: 18 }}>{incidentTelemetry.metrics.values?.req_rate ?? 'N/A'}</div></div>
                      <div className="card" style={{ background: 'var(--bg-elev)' }}><div className="dim">P95 Latency</div><div className="mono" style={{ fontSize: 18 }}>{incidentTelemetry.metrics.values?.p95_ms != null ? `${incidentTelemetry.metrics.values.p95_ms} ms` : 'N/A'}</div></div>
                      <div className="card" style={{ background: 'var(--bg-elev)' }}><div className="dim">Error Ratio</div><div className="mono" style={{ fontSize: 18 }}>{incidentTelemetry.metrics.values?.error_ratio_pct != null ? `${incidentTelemetry.metrics.values.error_ratio_pct}%` : 'N/A'}</div></div>
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                    {detailInc.primary_service_id && onOpenService && (
                      <button className="btn btn-sm btn-primary" onClick={() => onOpenService(detailInc.primary_service_id)}>Open Service Metrics</button>
                    )}
                    {(incidentTelemetry?.grafana_links?.dashboard || selectedDetail.grafana_url) && (
                      <a className="btn btn-sm" href={incidentTelemetry?.grafana_links?.dashboard || selectedDetail.grafana_url} target="_blank" rel="noreferrer">Open Grafana <ExternalLink size={12} /></a>
                    )}
                  </div>
                </div>
              )}

              {detailTab === 'logs' && (
                <div>
                  {telemetryLoading ? (
                    <div className="dim">Loading redacted Loki logs...</div>
                  ) : incidentTelemetry?.logs?.source_available === false ? (
                    <div className="empty">Loki logs unavailable for {detailInc.service_name || 'service'}.</div>
                  ) : (incidentTelemetry?.logs?.entries || []).length > 0 ? (
                    <div className="table-wrap" style={{ marginBottom: 10 }}>
                      <table>
                        <thead><tr><th>Time</th><th>Severity</th><th>Trace ID</th><th>Message (Redacted)</th></tr></thead>
                        <tbody>
                          {incidentTelemetry.logs.entries.slice(0, 15).map((l, idx) => (
                            <tr key={idx}>
                              <td className="dim">{fmtTime(l.observed_at)}</td>
                              <td><Badge value={l.severity} /></td>
                              <td className="mono">{l.trace_id || '—'}</td>
                              <td style={{ fontSize: 12 }}>{l.message}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="empty">No matching Loki logs in the incident time window.</div>
                  )}
                  <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                    {onNavigateModule && <button className="btn btn-sm btn-primary" onClick={() => onNavigateModule('evidence', detailInc.incident_id)}>Open Evidence Explorer</button>}
                    {incidentTelemetry?.grafana_links?.loki_explore && (
                      <a className="btn btn-sm" href={incidentTelemetry.grafana_links.loki_explore} target="_blank" rel="noreferrer">Loki Explore <ExternalLink size={12} /></a>
                    )}
                  </div>
                </div>
              )}

              {detailTab === 'traces' && (
                <div>
                  {telemetryLoading ? (
                    <div className="dim">Loading Tempo distributed traces...</div>
                  ) : incidentTelemetry?.traces?.source_available === false ? (
                    <div className="empty">Tempo traces unavailable for {detailInc.service_name || 'service'}.</div>
                  ) : (incidentTelemetry?.traces?.items || []).length > 0 ? (
                    <div className="table-wrap" style={{ marginBottom: 10 }}>
                      <table>
                        <thead><tr><th>Trace ID</th><th>Root Service</th><th>Operation</th><th>Duration (ms)</th></tr></thead>
                        <tbody>
                          {incidentTelemetry.traces.items.map((t, idx) => (
                            <tr key={idx}>
                              <td className="mono">{t.traceID || t.trace_id}</td>
                              <td className="mono">{t.rootServiceName || detailInc.service_name}</td>
                              <td className="mono">{t.rootTraceName || '—'}</td>
                              <td className="mono">{t.durationMs ?? '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="empty">No Tempo traces returned for {detailInc.service_name || 'service'}.</div>
                  )}
                  <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                    {detailInc.primary_service_id && onOpenService && <button className="btn btn-sm btn-primary" onClick={() => onOpenService(detailInc.primary_service_id)}>Open Service Traces</button>}
                    {incidentTelemetry?.grafana_links?.tempo_explore && (
                      <a className="btn btn-sm" href={incidentTelemetry.grafana_links.tempo_explore} target="_blank" rel="noreferrer">Tempo Explore <ExternalLink size={12} /></a>
                    )}
                  </div>
                </div>
              )}

              {detailTab === 'evidence' && (
                <div>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>ID</th><th>Source</th><th>Stance</th><th>Trace ID</th><th>Summary (Redacted)</th><th>Observed</th></tr></thead>
                      <tbody>
                        {(selectedDetail.evidence || []).map((e) => (
                          <tr key={e.evidence_id}>
                            <td className="mono">#{e.evidence_id}</td>
                            <td><Badge value={e.source_type} /></td>
                            <td><Badge value={e.stance} /></td>
                            <td className="mono">{e.trace_id || '—'}</td>
                            <td style={{ fontSize: 12 }}>{e.summary_redacted}</td>
                            <td className="dim">{fmtTime(e.observed_at)}</td>
                          </tr>
                        ))}
                        {(selectedDetail.evidence || []).length === 0 && <tr><td colSpan={6} className="empty">No evidence linked yet.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                  {onNavigateModule && <button className="btn btn-sm mt" onClick={() => onNavigateModule('evidence', detailInc.incident_id)}>Open Evidence Explorer</button>}
                </div>
              )}

              {detailTab === 'rca' && (
                <div>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Analysis ID</th><th>Iteration</th><th>Status</th><th>Ranker</th><th>Graph</th><th>Created</th></tr></thead>
                      <tbody>
                        {(selectedDetail.rca_analyses || []).map((r) => (
                          <tr key={r.analysis_id}>
                            <td className="mono">{r.analysis_id}</td>
                            <td className="mono">v{r.iteration_no}</td>
                            <td><Badge value={r.analysis_status} /></td>
                            <td className="mono">{r.ranking_version}</td>
                            <td className="mono">{r.graph_version}</td>
                            <td className="dim">{fmtTime(r.created_at)}</td>
                          </tr>
                        ))}
                        {(selectedDetail.rca_analyses || []).length === 0 && <tr><td colSpan={6} className="empty">No RCA analysis run for this incident yet.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                  {onNavigateModule && <button className="btn btn-sm btn-primary mt" onClick={() => onNavigateModule('rca', detailInc.incident_id)}>Open Root-Cause Analysis</button>}
                </div>
              )}

              {detailTab === 'diagnostics' && (
                <div>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Session</th><th>Status</th><th>Probes</th><th>H Before → After</th><th>Stop Reason</th><th>Started</th></tr></thead>
                      <tbody>
                        {(selectedDetail.diagnostic_sessions || []).map((d) => (
                          <tr key={d.session_id}>
                            <td className="mono">{d.session_id}</td>
                            <td><Badge value={d.status} /></td>
                            <td className="mono">{d.probes_executed}</td>
                            <td className="mono">{d.initial_entropy_bits ?? '—'} → {d.final_entropy_bits ?? '—'}</td>
                            <td className="mono dim">{d.stopping_reason || '—'}</td>
                            <td className="dim">{fmtTime(d.started_at)}</td>
                          </tr>
                        ))}
                        {(selectedDetail.diagnostic_sessions || []).length === 0 && <tr><td colSpan={6} className="empty">No diagnostic sessions recorded.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                  {onNavigateModule && <button className="btn btn-sm mt" onClick={() => onNavigateModule('diagnostics', detailInc.incident_id)}>Open Active Diagnostics</button>}
                </div>
              )}

              {detailTab === 'invariants' && (
                <div>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Eval ID</th><th>Invariant</th><th>Status</th><th>Violations</th><th>Evaluated</th></tr></thead>
                      <tbody>
                        {(selectedDetail.invariant_evaluations || []).map((ev) => (
                          <tr key={ev.evaluation_id}>
                            <td className="mono">#{ev.evaluation_id}</td>
                            <td className="mono">{ev.invariant_code}</td>
                            <td><Badge value={ev.status} /></td>
                            <td className="mono">{ev.violation_count}</td>
                            <td className="dim">{fmtTime(ev.evaluated_at)}</td>
                          </tr>
                        ))}
                        {(selectedDetail.invariant_evaluations || []).length === 0 && <tr><td colSpan={5} className="empty">No behavioral invariant evaluations linked.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                  {onNavigateModule && <button className="btn btn-sm mt" onClick={() => onNavigateModule('invariants', detailInc.incident_id)}>Open Behavioral Validation</button>}
                </div>
              )}

              {detailTab === 'recommendations' && (
                <div>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Action</th><th>Target</th><th>Risk</th><th>Mode</th><th>Status</th><th>Created</th></tr></thead>
                      <tbody>
                        {(selectedDetail.recommendations || []).map((ac) => (
                          <tr key={ac.action_id}>
                            <td className="mono">{ac.action_code}</td>
                            <td className="mono">{ac.target_service_name}</td>
                            <td><Badge value={ac.risk_level} /></td>
                            <td><Badge value={ac.execution_mode} /></td>
                            <td><Badge value={ac.status} /></td>
                            <td className="dim">{fmtTime(ac.created_at)}</td>
                          </tr>
                        ))}
                        {(selectedDetail.recommendations || []).length === 0 && <tr><td colSpan={6} className="empty">No recommendations generated yet (SIMULATION_ONLY).</td></tr>}
                      </tbody>
                    </table>
                  </div>
                  {onNavigateModule && <button className="btn btn-sm mt" onClick={() => onNavigateModule('recommendations', detailInc.incident_id)}>Open Recommendations</button>}
                </div>
              )}

              {detailTab === 'verification' && (
                <div>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>ID</th><th>Execution</th><th>Status</th><th>Kind</th><th>Summary</th><th>Verified</th></tr></thead>
                      <tbody>
                        {(selectedDetail.verifications || []).map((v) => (
                          <tr key={v.verification_id}>
                            <td className="mono">#{v.verification_id}</td>
                            <td className="mono">#{v.rec_execution_id}</td>
                            <td><Badge value={v.status} /></td>
                            <td><Badge value={v.observation_kind} /></td>
                            <td style={{ fontSize: 12 }}>{v.summary}</td>
                            <td className="dim">{fmtTime(v.verified_at)}</td>
                          </tr>
                        ))}
                        {(selectedDetail.verifications || []).length === 0 && <tr><td colSpan={6} className="empty">No simulated verification records linked.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                  {onNavigateModule && (
                    <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
                      <button className="btn btn-sm" onClick={() => onNavigateModule('approvals', detailInc.incident_id)}>Open Approval Center</button>
                      <button className="btn btn-sm" onClick={() => onNavigateModule('verification', detailInc.incident_id)}>Open Recovery Verification</button>
                    </div>
                  )}
                </div>
              )}

              {detailTab === 'audit' && (
                <div>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Audit ID</th><th>Event</th><th>Actor</th><th>Role</th><th>Outcome</th><th>Time</th></tr></thead>
                      <tbody>
                        {(selectedDetail.audit_events || []).map((a) => (
                          <tr key={a.audit_id}>
                            <td className="mono">#{a.audit_id}</td>
                            <td className="mono">{a.event_type}</td>
                            <td className="mono">{a.actor_id}</td>
                            <td><Badge value={a.actor_role} /></td>
                            <td><Badge value={a.outcome} /></td>
                            <td className="dim">{fmtTime(a.created_at)}</td>
                          </tr>
                        ))}
                        {(selectedDetail.audit_events || []).length === 0 && <tr><td colSpan={6} className="empty">No audit events linked to this incident.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                  {onNavigateModule && <button className="btn btn-sm mt" onClick={() => onNavigateModule('audit', detailInc.incident_id)}>Open Audit History</button>}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
