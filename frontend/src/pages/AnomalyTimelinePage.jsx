import React from 'react';
import {
  Activity, AlertTriangle, ArrowUpDown, Clock, Cpu, Download, ExternalLink,
  Play, RefreshCw, RotateCcw, Search, ShieldAlert, Sparkles, XCircle,
} from 'lucide-react';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart,
  ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

const PROM_SERVICES = [
  'api-gateway', 'auth-service', 'catalog-service', 'booking-service',
  'payment-service', 'notification-service', 'admin-service',
];

const METRIC_OPTIONS = [
  { key: 'http_latency_p95', label: 'HTTP Latency P95 (s)' },
  { key: 'process_cpu_usage', label: 'CPU Usage (ratio)' },
  { key: 'jvm_heap_used_bytes', label: 'JVM Heap Used (bytes)' },
  { key: 'http_request_rate', label: 'HTTP Request Rate (req/s)' },
  { key: 'http_error_rate', label: 'HTTP Error Rate (req/s)' },
  { key: 'jvm_threads_live', label: 'Live JVM Threads' },
  { key: 'hikaricp_connections_active', label: 'HikariCP Active' },
];

const SEV_COLOR = { CRITICAL: '#ef4444', HIGH: '#f97316', MEDIUM: '#f59e0b', LOW: '#38bdf8' };

function MiniBar({ title, data, xKey = 'name', yKey = 'value', color = '#38bdf8', colorMap = null }) {
  return (
    <div className="card">
      <div className="card-title"><span>{title}</span></div>
      {!data || data.length === 0 ? (
        <div className="empty" style={{ height: 145, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>No data</div>
      ) : (
        <div style={{ width: '100%', height: 145 }}>
          <ResponsiveContainer>
            <BarChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey={xKey} tick={{ fontSize: 9 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={34} />
              <Tooltip />
              <Bar dataKey={yKey} fill={color} radius={[4, 4, 0, 0]}>
                {colorMap && data.map((d, i) => <Cell key={i} fill={colorMap[d[xKey]] || color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function AnomalyTimelinePage({
  items = [],
  total = 0,
  analytics = null,
  timeline = null,
  models = [],
  detStatus = null,
  services = [],
  filters = {},
  onFiltersChange,
  timelineService = 'api-gateway',
  timelineMetric = 'http_latency_p95',
  timelineWindow = 60,
  onTimelineChange,
  selectedDetail = null,
  detailLoading = false,
  userRole = 'VIEWER',
  autoRefresh = true,
  backendUnavailable = false,
  lastUpdated = null,
  busyAction = null,
  onToggleAutoRefresh,
  onRefresh,
  onRunDetection,
  onTrainModels,
  onExportCsv,
  onSelectAnomaly,
  onCloseDetail,
  onOpenIncident,
  onOpenRca,
}) {
  const roleUp = String(userRole).toUpperCase();
  const canRun = ['OPERATOR', 'APPROVER', 'ADMIN'].includes(roleUp);
  const canTrain = roleUp === 'ADMIN';

  const limit = filters.limit || 25;
  const offset = filters.offset || 0;
  const pageNo = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  const sevChart = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((k) => ({ name: k, value: analytics?.by_severity?.[k] || 0 }));
  const detChart = Object.entries(analytics?.by_detector || {}).map(([name, value]) => ({ name, value }));
  const svcChart = (analytics?.by_service || []).slice(0, 7).map((s) => ({ name: String(s.service_name || '').replace('-service', ''), value: s.count }));
  const metricChart = (analytics?.by_metric || []).slice(0, 6).map((m) => ({ name: m.metric, value: m.count }));

  const toggleSort = (col) => {
    if (filters.sort_by === col) {
      onFiltersChange({ ...filters, sort_dir: filters.sort_dir === 'asc' ? 'desc' : 'asc', offset: 0 });
    } else {
      onFiltersChange({ ...filters, sort_by: col, sort_dir: col === 'detected_at' || col === 'anomaly_score' ? 'desc' : 'asc', offset: 0 });
    }
  };

  const resetFilters = () => onFiltersChange({
    service_id: '', severity: 'ALL', detector_name: 'ALL', signal_type: 'ALL',
    has_incident: '', q: '', range: 'ALL', custom_start: '', custom_end: '',
    sort_by: 'detected_at', sort_dir: 'desc', limit: 25, offset: 0,
  });

  const detailAnom = selectedDetail?.anomaly;
  const sched = detStatus?.scheduler || {};

  // Build timeline markers that align cleanly with loaded metric points (no fake interpolation!)
  const validPoints = (timeline?.points || []).filter((p) => p.value != null);
  const matchingMarkers = (timeline?.markers || []).filter(
    (m) => m.metric_or_event_key === timelineMetric || m.metric_or_event_key.startsWith(timelineMetric),
  );

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          Backend connection lost — unable to refresh live anomalies. Showing last received data.
        </div>
      )}

      {/* SECTION A — HEADER */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>Anomaly Timeline</span>
              <Badge value="SIMULATION_ONLY" />
              <Badge
                value={backendUnavailable ? 'DOWN' : (autoRefresh ? 'UP' : 'UNKNOWN')}
                label={backendUnavailable ? 'BACKEND UNREACHABLE' : (autoRefresh ? 'LIVE 5s' : 'PAUSED')}
              />
              <Badge value={sched.running ? 'UP' : 'UNKNOWN'} label={sched.running ? 'SCHEDULER ON' : 'SCHEDULER OFF'} />
            </div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Updated: {lastUpdated ? fmtTime(lastUpdated) : '—'} • Last Sweep: {sched.last_run_at ? fmtTime(sched.last_run_at) : 'Manual only'}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <select
              className="input"
              aria-label="Anomaly date range"
              value={filters.range || 'ALL'}
              onChange={(e) => onFiltersChange({ ...filters, range: e.target.value, offset: 0 })}
            >
              <option value="ALL">All Time</option>
              <option value="15m">Last 15m</option>
              <option value="30m">Last 30m</option>
              <option value="1h">Last 1h</option>
              <option value="6h">Last 6h</option>
              <option value="24h">Last 24h</option>
              <option value="7d">Last 7d</option>
              <option value="custom">Custom Range</option>
            </select>
            {filters.range === 'custom' && (
              <>
                <input type="datetime-local" className="input" aria-label="Custom start" value={filters.custom_start || ''} onChange={(e) => onFiltersChange({ ...filters, custom_start: e.target.value, offset: 0 })} />
                <input type="datetime-local" className="input" aria-label="Custom end" value={filters.custom_end || ''} onChange={(e) => onFiltersChange({ ...filters, custom_end: e.target.value, offset: 0 })} />
              </>
            )}
            {onToggleAutoRefresh && (
              <button className="btn btn-sm" onClick={onToggleAutoRefresh}>Auto: {autoRefresh ? '5s ON' : 'OFF'}</button>
            )}
            <button className="btn btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            {canRun && onRunDetection && (
              <button className="btn btn-primary btn-sm" disabled={busyAction === 'run'} onClick={onRunDetection}>
                <Play size={12} /> {busyAction === 'run' ? 'Running...' : 'Run Detection'}
              </button>
            )}
            {canTrain && onTrainModels && (
              <button className="btn btn-sm" disabled={busyAction === 'train'} onClick={onTrainModels}>
                <Sparkles size={12} /> {busyAction === 'train' ? 'Training...' : 'Train Models'}
              </button>
            )}
            {onExportCsv && (
              <button className="btn btn-sm" onClick={onExportCsv}><Download size={12} /> Export CSV</button>
            )}
          </div>
        </div>
      </div>

      {/* SECTION B — 8 SUMMARY KPI CARDS */}
      <div className="grid grid-4">
        <div className="card"><div className="card-title"><span>Total Anomalies</span><Activity size={15} color="#38bdf8" /></div><div className="kpi-val">{analytics?.total ?? total}</div><div className="kpi-sub">Unique detector findings</div></div>
        <div className="card"><div className="card-title"><span>Critical</span><XCircle size={15} color="#ef4444" /></div><div className="kpi-val" style={{ color: '#ef4444' }}>{analytics?.critical ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>High Severity</span><AlertTriangle size={15} color="#f59e0b" /></div><div className="kpi-val" style={{ color: '#f59e0b' }}>{analytics?.high ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Affected Services</span><Cpu size={15} color="#a78bfa" /></div><div className="kpi-val">{analytics?.affected_services ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Linked to Incidents</span><ShieldAlert size={15} color="#38bdf8" /></div><div className="kpi-val">{analytics?.linked_to_incidents ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Behavioral Anomalies</span><AlertTriangle size={15} color="#a78bfa" /></div><div className="kpi-val">{analytics?.behavioral_count ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Operational Anomalies</span><Activity size={15} color="#22c55e" /></div><div className="kpi-val">{analytics?.operational_count ?? '—'}</div></div>
        <div className="card"><div className="card-title"><span>Scheduler Cycles</span><Clock size={15} color="#38bdf8" /></div><div className="kpi-val">{sched.cycles_completed ?? 0}</div><div className="kpi-sub">{sched.cycles_failed ?? 0} failed</div></div>
      </div>

      {/* SECTION C — INTERACTIVE ANOMALY TIMELINE */}
      <div className="card mt">
        <div className="card-title">
          <span>Interactive Metric &amp; Anomaly Timeline</span>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
            <select className="input" aria-label="Timeline service" value={timelineService} onChange={(e) => onTimelineChange && onTimelineChange(e.target.value, timelineMetric, timelineWindow)}>
              {PROM_SERVICES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select className="input" aria-label="Timeline metric" value={timelineMetric} onChange={(e) => onTimelineChange && onTimelineChange(timelineService, e.target.value, timelineWindow)}>
              {METRIC_OPTIONS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
            </select>
            <select className="input" aria-label="Timeline window" value={timelineWindow} onChange={(e) => onTimelineChange && onTimelineChange(timelineService, timelineMetric, Number(e.target.value))}>
              <option value={15}>15m</option>
              <option value={30}>30m</option>
              <option value={60}>1h</option>
              <option value={360}>6h</option>
              <option value={1440}>24h</option>
            </select>
            {timeline?.grafana_url && (
              <a className="btn btn-sm" href={timeline.grafana_url} target="_blank" rel="noreferrer">Grafana <ExternalLink size={12} /></a>
            )}
          </div>
        </div>
        {!timeline?.source_available ? (
          <div className="empty" style={{ height: 210, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            Prometheus telemetry unavailable for {timelineService} / {timelineMetric}
          </div>
        ) : validPoints.length === 0 ? (
          <div className="empty" style={{ height: 210, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            No samples returned for {timelineService} ({timelineMetric}) in last {timelineWindow}m
          </div>
        ) : (
          <div style={{ width: '100%', height: 220 }}>
            <ResponsiveContainer>
              <LineChart data={timeline.points}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} width={52} />
                <Tooltip />
                <Line type="monotone" dataKey="value" name={`${timelineMetric} (${timeline.unit})`} stroke="#38bdf8" dot={false} connectNulls={false} strokeWidth={2} />
                {matchingMarkers.map((mk) => (
                  <ReferenceDot
                    key={mk.anomaly_id}
                    x={mk.ts}
                    y={mk.observed_value ?? undefined}
                    r={5}
                    fill={SEV_COLOR[mk.severity] || '#f59e0b'}
                    stroke="#0f172a"
                    style={{ cursor: 'pointer' }}
                    onClick={() => onSelectAnomaly && onSelectAnomaly(mk.anomaly_id)}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
        <div className="dim" style={{ fontSize: 11, marginTop: 6 }}>
          Gaps preserved where telemetry is missing • {matchingMarkers.length} matching anomaly marker(s) in window
        </div>
      </div>

      {/* SECTION D — 6 ANALYTICS CHARTS */}
      <div className="grid grid-3 mt">
        <div className="card">
          <div className="card-title"><span>Anomaly Trend</span></div>
          {!analytics?.trend?.length ? (
            <div className="empty" style={{ height: 145, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>No trend data</div>
          ) : (
            <div style={{ width: '100%', height: 145 }}>
              <ResponsiveContainer>
                <AreaChart data={analytics.trend}>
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
        <MiniBar title="Severity Distribution" data={sevChart} colorMap={SEV_COLOR} />
        <MiniBar title="By Service" data={svcChart} color="#a78bfa" />
        <MiniBar title="By Algorithm" data={detChart} color="#22c55e" />
        <MiniBar title="By Metric" data={metricChart} color="#f59e0b" />
        <MiniBar title="Operational vs Behavioral" data={analytics?.signal_breakdown || []} colorMap={{ Operational: '#38bdf8', Behavioral: '#a78bfa' }} />
      </div>

      {/* SECTION E — ISOLATION FOREST MODEL STATUS */}
      <div className="card mt">
        <div className="card-title">
          <span>Isolation Forest Model Readiness</span>
          <span className="dim mono" style={{ fontSize: 11 }}>{models.filter((m) => m.status === 'READY').length} / {models.length} READY</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Service</th><th>Status</th><th>Samples</th><th>Features</th><th>Model Version</th></tr></thead>
            <tbody>
              {models.map((m) => (
                <tr key={m.service_name}>
                  <td className="mono">{m.service_name}</td>
                  <td><Badge value={m.status} /></td>
                  <td className="mono">{m.sample_count ?? 0}</td>
                  <td className="mono">{(m.feature_order || []).length}</td>
                  <td className="mono dim">{m.version || 'iforest-v1'}</td>
                </tr>
              ))}
              {models.length === 0 && <tr><td colSpan={5} className="empty">No Isolation Forest metadata loaded.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION F — ANOMALY EVENT TABLE */}
      <div className="card mt">
        <div className="card-title">
          <span>Anomaly Events ({total} matching)</span>
          <span className="dim mono" style={{ fontSize: 11 }}>Page {pageNo} / {totalPages}</span>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
            <Search size={13} style={{ position: 'absolute', left: 8, color: 'var(--text-dim)' }} />
            <input className="input" style={{ paddingLeft: 26 }} placeholder="Search ID, metric, detector..." value={filters.q || ''} onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })} />
          </div>
          <select className="input" aria-label="Service filter" value={filters.service_id || ''} onChange={(e) => onFiltersChange({ ...filters, service_id: e.target.value, offset: 0 })}>
            <option value="">All Services</option>
            {services.map((s) => <option key={s.service_id} value={String(s.service_id)}>{s.name}</option>)}
          </select>
          <select className="input" aria-label="Severity filter" value={filters.severity || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, severity: e.target.value, offset: 0 })}>
            <option value="ALL">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select className="input" aria-label="Algorithm filter" value={filters.detector_name || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, detector_name: e.target.value, offset: 0 })}>
            <option value="ALL">All Algorithms</option>
            <option value="THRESHOLD">THRESHOLD</option>
            <option value="ZSCORE">ZSCORE</option>
            <option value="ISOLATION_FOREST">ISOLATION_FOREST</option>
            <option value="INVARIANT">INVARIANT</option>
          </select>
          <select className="input" aria-label="Signal type filter" value={filters.signal_type || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, signal_type: e.target.value, offset: 0 })}>
            <option value="ALL">All Types</option>
            <option value="METRIC">Operational (METRIC)</option>
            <option value="BEHAVIORAL_ANOMALY">Behavioral</option>
          </select>
          <button className="btn btn-sm" onClick={resetFilters}><RotateCcw size={12} /> Clear Filters</button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th><button className="btn btn-sm" onClick={() => toggleSort('anomaly_id')}>ID <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('detected_at')}>Detected <ArrowUpDown size={10} /></button></th>
                <th>Service</th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('metric_or_event_key')}>Metric <ArrowUpDown size={10} /></button></th>
                <th>Observed</th><th>Baseline</th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('detector_name')}>Algorithm <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('anomaly_score')}>Score <ArrowUpDown size={10} /></button></th>
                <th><button className="btn btn-sm" onClick={() => toggleSort('severity')}>Severity <ArrowUpDown size={10} /></button></th>
                <th>Quality</th><th>Incident</th><th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.anomaly_id}>
                  <td className="mono">#{a.anomaly_id}</td>
                  <td className="dim">{fmtTime(a.detected_at)}</td>
                  <td className="mono">{a.service_name || `#${a.service_id}`}</td>
                  <td className="mono" style={{ maxWidth: 160, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={a.metric_or_event_key}>{a.metric_or_event_key}</td>
                  <td className="mono">{a.observed_value != null ? Number(a.observed_value).toFixed(3) : 'N/A'}</td>
                  <td className="mono">{a.baseline_value != null ? Number(a.baseline_value).toFixed(3) : 'N/A'}</td>
                  <td><Badge value={a.detector_name} /></td>
                  <td className="mono">{a.anomaly_score != null ? Number(a.anomaly_score).toFixed(3) : '—'}</td>
                  <td><Badge value={a.severity} /></td>
                  <td><Badge value={a.data_quality_status} /></td>
                  <td>
                    {a.incident_id != null ? (
                      <button className="btn btn-sm" onClick={() => onOpenIncident && onOpenIncident(a.incident_id)}>#{a.incident_id}</button>
                    ) : '—'}
                  </td>
                  <td>
                    <button className="btn btn-sm btn-primary" onClick={() => onSelectAnomaly && onSelectAnomaly(a.anomaly_id)}>View Details</button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && <tr><td colSpan={12} className="empty">No anomalies match the selected filters.</td></tr>}
            </tbody>
          </table>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10 }}>
          <span className="dim" style={{ fontSize: 12 }}>Showing {items.length === 0 ? 0 : offset + 1}–{offset + items.length} of {total}</span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button className="btn btn-sm" disabled={offset <= 0} onClick={() => onFiltersChange({ ...filters, offset: Math.max(0, offset - limit) })}>Prev</button>
            <button className="btn btn-sm" disabled={offset + limit >= total} onClick={() => onFiltersChange({ ...filters, offset: offset + limit })}>Next</button>
          </div>
        </div>
      </div>

      {/* SECTION G — ANOMALY DETAILS DRAWER */}
      {(detailLoading || detailAnom) && (
        <div className="card mt" style={{ borderColor: '#38bdf8' }}>
          <div className="card-title">
            <span>{detailAnom ? `Anomaly #${detailAnom.anomaly_id} — ${detailAnom.metric_or_event_key}` : 'Loading Anomaly Details...'}</span>
            <div style={{ display: 'flex', gap: 6 }}>
              {selectedDetail?.grafana_url && (
                <a className="btn btn-sm" href={selectedDetail.grafana_url} target="_blank" rel="noreferrer">Open in Grafana <ExternalLink size={12} /></a>
              )}
              {onCloseDetail && <button className="btn btn-sm" onClick={onCloseDetail}>Close</button>}
            </div>
          </div>
          {detailLoading ? (
            <div className="dim">Loading anomaly evidence, linked incident, RCA, logs, and traces...</div>
          ) : (
            <div>
              <div className="grid grid-3" style={{ marginBottom: 12 }}>
                <div><strong>Service:</strong> <span className="mono">{detailAnom.service_name || `#${detailAnom.service_id}`}</span></div>
                <div><strong>Severity:</strong> <Badge value={detailAnom.severity} /></div>
                <div><strong>Algorithm:</strong> <Badge value={detailAnom.detector_name} /> <span className="mono dim">{detailAnom.detector_version}</span></div>
                <div><strong>Observed:</strong> <span className="mono">{detailAnom.observed_value ?? 'N/A'}</span></div>
                <div><strong>Baseline:</strong> <span className="mono">{detailAnom.baseline_value ?? 'N/A'}</span></div>
                <div><strong>Threshold:</strong> <span className="mono">{detailAnom.configured_threshold ?? 'N/A'}</span></div>
                <div><strong>Deviation:</strong> <span className="mono">{selectedDetail.deviation ?? 'N/A'}</span></div>
                <div><strong>Score:</strong> <span className="mono">{detailAnom.anomaly_score ?? '—'}</span></div>
                <div><strong>Quality:</strong> <Badge value={detailAnom.data_quality_status} /></div>
                <div style={{ gridColumn: '1 / -1' }}><strong>Explanation:</strong> <span className="dim">{detailAnom.explanation}</span></div>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
                {selectedDetail.incident && onOpenIncident && (
                  <button className="btn btn-sm btn-primary" onClick={() => onOpenIncident(selectedDetail.incident.incident_id)}>
                    View Incident #{selectedDetail.incident.incident_id}
                  </button>
                )}
                {selectedDetail.incident && onOpenRca && (
                  <button className="btn btn-sm" onClick={() => onOpenRca(selectedDetail.incident.incident_id)}>
                    Analyze Root Cause
                  </button>
                )}
              </div>
              {selectedDetail.evidence && (
                <div style={{ marginBottom: 10, padding: '8px 10px', borderRadius: 8, background: 'var(--bg-elev)' }}>
                  <strong style={{ fontSize: 12 }}>Linked Evidence #{selectedDetail.evidence.evidence_id}:</strong>{' '}
                  <Badge value={selectedDetail.evidence.source_type} /> <Badge value={selectedDetail.evidence.stance} />{' '}
                  <span className="dim" style={{ fontSize: 12 }}>{selectedDetail.evidence.summary_redacted}</span>
                </div>
              )}
              <div className="grid grid-2">
                <div>
                  <strong style={{ fontSize: 12 }}>Related Redacted Logs (Loki)</strong>
                  {selectedDetail.logs?.source_available === false ? (
                    <div className="dim" style={{ fontSize: 12, marginTop: 4 }}>Loki unavailable</div>
                  ) : (selectedDetail.logs?.entries || []).length === 0 ? (
                    <div className="dim" style={{ fontSize: 12, marginTop: 4 }}>No matching logs in bounded window.</div>
                  ) : (
                    <div style={{ marginTop: 4, display: 'flex', flexDirection: 'column', gap: 4 }}>
                      {selectedDetail.logs.entries.slice(0, 5).map((l, i) => (
                        <div key={i} className="mono dim" style={{ fontSize: 11, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          [{l.severity}] {l.message}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <div>
                  <strong style={{ fontSize: 12 }}>Related Traces (Tempo)</strong>
                  {selectedDetail.traces?.source_available === false ? (
                    <div className="dim" style={{ fontSize: 12, marginTop: 4 }}>Tempo unavailable</div>
                  ) : (selectedDetail.traces?.items || []).length === 0 ? (
                    <div className="dim" style={{ fontSize: 12, marginTop: 4 }}>No traces returned.</div>
                  ) : (
                    <div style={{ marginTop: 4, display: 'flex', flexDirection: 'column', gap: 4 }}>
                      {selectedDetail.traces.items.slice(0, 5).map((t, i) => (
                        <div key={i} className="mono dim" style={{ fontSize: 11 }}>
                          {t.traceID || t.trace_id} • {t.rootTraceName || '—'} ({t.durationMs ?? '—'}ms)
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
