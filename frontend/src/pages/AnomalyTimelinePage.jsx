import React from 'react';
import {
  Activity, AlertTriangle, ArrowUpDown, Cpu, FileSearch, GitBranch,
  RefreshCw, RotateCcw, Search, ShieldAlert, XCircle,
} from 'lucide-react';
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart,
  ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

const PROM_SERVICES = [
  'api-gateway', 'auth-service', 'catalog-service', 'booking-service',
  'payment-service', 'notification-service', 'admin-service',
];

const METRIC_OPTIONS = [
  { key: 'http_latency_p95', label: 'API Response Time (P95 s)' },
  { key: 'process_cpu_usage', label: 'CPU Utilization (ratio)' },
  { key: 'jvm_heap_used_bytes', label: 'Memory Usage (JVM Heap bytes)' },
  { key: 'http_request_rate', label: 'HTTP Request Rate (req/s)' },
  { key: 'http_error_rate', label: 'HTTP Error Rate (req/s)' },
  { key: 'hikaricp_connections_active', label: 'DB Pool Active' },
];

const SEV_COLOR = { CRITICAL: '#ef4444', HIGH: '#f97316', MEDIUM: '#f59e0b', LOW: '#38bdf8' };

export function AnomalyTimelinePage({
  items = [],
  total = 0,
  analytics = null,
  timeline = null,
  services = [],
  filters = {},
  onFiltersChange,
  timelineService = 'api-gateway',
  timelineMetric = 'http_latency_p95',
  timelineWindow = 60,
  onTimelineChange,
  selectedDetail = null,
  detailLoading = false,
  autoRefresh = true,
  backendUnavailable = false,
  lastUpdated = null,
  userRole = 'VIEWER',
  busyActionKey = null,
  onToggleAutoRefresh,
  onRefresh,
  onRunDetection,
  onTrainModels,
  onSelectAnomaly,
  onCloseDetail,
  onOpenIncident,
  onOpenRca,
  onOpenEvidence,
}) {
  const limit = filters.limit || 25;
  const offset = filters.offset || 0;
  const pageNo = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  const sevChart = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((k) => ({
    name: k,
    value: analytics?.by_severity?.[k] || 0,
  }));
  const svcChart = (analytics?.by_service || []).slice(0, 7).map((s) => ({
    name: String(s.service_name || '').replace('-service', ''),
    value: s.count,
  }));

  const toggleSort = (col) => {
    if (filters.sort_by === col) {
      onFiltersChange({ ...filters, sort_dir: filters.sort_dir === 'asc' ? 'desc' : 'asc', offset: 0 });
    } else {
      onFiltersChange({ ...filters, sort_by: col, sort_dir: col === 'detected_at' ? 'desc' : 'asc', offset: 0 });
    }
  };

  const resetFilters = () => onFiltersChange({
    service_id: '', severity: 'ALL', detector_name: 'ALL', signal_type: 'ALL',
    metric_or_event_key: '', has_incident: '', q: '', range: 'ALL',
    custom_start: '', custom_end: '', sort_by: 'detected_at', sort_dir: 'desc', limit: 25, offset: 0,
  });

  const validPoints = (timeline?.points || []).filter((p) => p.value != null);
  const matchingMarkers = (timeline?.markers || []).filter(
    (m) => m.metric_or_event_key === timelineMetric || String(m.metric_or_event_key || '').startsWith(timelineMetric),
  );
  const detailAnom = selectedDetail?.anomaly;

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          Backend connection lost — unable to refresh live anomalies. Showing last received data.
        </div>
      )}

      {/* SECTION 1 — HEADER, SERVICE, METRIC, TIME RANGE & REFRESH */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>Anomaly Timeline</span>
              <Badge
                value={backendUnavailable ? 'DOWN' : (autoRefresh ? 'UP' : 'UNKNOWN')}
                label={backendUnavailable ? 'DISCONNECTED' : (autoRefresh ? 'LIVE' : 'PAUSED')}
              />
            </div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Last updated: {lastUpdated ? fmtTime(lastUpdated) : '—'}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <select
              className="input"
              aria-label="Timeline service"
              value={timelineService}
              onChange={(e) => onTimelineChange && onTimelineChange(e.target.value, timelineMetric, timelineWindow)}
            >
              {PROM_SERVICES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select
              className="input"
              aria-label="Timeline metric"
              value={timelineMetric}
              onChange={(e) => onTimelineChange && onTimelineChange(timelineService, e.target.value, timelineWindow)}
            >
              {METRIC_OPTIONS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
            </select>
            <select
              className="input"
              aria-label="Anomaly date range"
              value={filters.range || 'ALL'}
              onChange={(e) => {
                const v = e.target.value;
                onFiltersChange({ ...filters, range: v, offset: 0 });
                const mins = { '15m': 15, '1h': 60, '6h': 360, '24h': 1440 }[v];
                if (mins && onTimelineChange) onTimelineChange(timelineService, timelineMetric, mins);
              }}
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
                <input type="datetime-local" className="input" aria-label="Custom start" value={filters.custom_start || ''} onChange={(e) => onFiltersChange({ ...filters, custom_start: e.target.value, offset: 0 })} />
                <input type="datetime-local" className="input" aria-label="Custom end" value={filters.custom_end || ''} onChange={(e) => onFiltersChange({ ...filters, custom_end: e.target.value, offset: 0 })} />
              </>
            )}
            {onToggleAutoRefresh && (
              <button type="button" className="btn btn-sm" onClick={onToggleAutoRefresh}>
                Auto: {autoRefresh ? 'ON' : 'OFF'}
              </button>
            )}
            <button type="button" className="btn btn-primary btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
            {String(userRole).toUpperCase() === 'OPERATOR' && onRunDetection && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={Boolean(busyActionKey)}
                onClick={onRunDetection}
              >
                {busyActionKey === 'det:run' ? 'Detecting...' : 'Run Detection'}
              </button>
            )}
            {String(userRole).toUpperCase() === 'ADMIN' && onTrainModels && (
              <button
                type="button"
                className="btn btn-sm"
                disabled={Boolean(busyActionKey)}
                onClick={onTrainModels}
              >
                {busyActionKey === 'det:train' ? 'Training...' : 'Train Models'}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* SECTION 2 — EXACTLY FIVE CLICKABLE SUMMARY CARDS */}
      <div className="grid" data-testid="anomaly-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: (filters.severity || 'ALL') === 'ALL' && !filters.has_incident ? '#38bdf8' : undefined }} onClick={() => onFiltersChange({ ...filters, severity: 'ALL', has_incident: '', offset: 0 })}>
          <div className="card-title"><span>Total Anomalies</span><Activity size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{analytics?.total ?? total}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: filters.severity === 'CRITICAL' ? '#ef4444' : undefined }} onClick={() => onFiltersChange({ ...filters, severity: 'CRITICAL', offset: 0 })}>
          <div className="card-title"><span>Critical Anomalies</span><XCircle size={15} color="#ef4444" /></div>
          <div className="kpi-val" style={{ color: '#ef4444' }}>{analytics?.critical ?? '—'}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: filters.severity === 'HIGH' ? '#f97316' : undefined }} onClick={() => onFiltersChange({ ...filters, severity: 'HIGH', offset: 0 })}>
          <div className="card-title"><span>High-Severity Anomalies</span><AlertTriangle size={15} color="#f97316" /></div>
          <div className="kpi-val" style={{ color: '#f97316' }}>{analytics?.high ?? '—'}</div>
        </button>
        <div className="card">
          <div className="card-title"><span>Affected Services</span><Cpu size={15} color="#a78bfa" /></div>
          <div className="kpi-val">{analytics?.affected_services ?? '—'}</div>
        </div>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: filters.has_incident === 'true' ? '#38bdf8' : undefined }} onClick={() => onFiltersChange({ ...filters, has_incident: 'true', offset: 0 })}>
          <div className="card-title"><span>Linked to Incidents</span><ShieldAlert size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{analytics?.linked_to_incidents ?? '—'}</div>
        </button>
      </div>

      {/* SECTION 3 — MAIN INTERACTIVE ANOMALY TIMELINE */}
      <div className="card mt">
        <div className="card-title">
          <span>{timelineService} — {timelineMetric} {timeline?.unit ? `(${timeline.unit})` : ''}</span>
          <span className="dim" style={{ fontSize: 11 }}>
            {matchingMarkers.length} anomaly marker(s) • Window: {timelineWindow}m
          </span>
        </div>
        {!timeline?.source_available ? (
          <div className="empty" style={{ height: 220, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            Prometheus telemetry unavailable for {timelineService} / {timelineMetric}
          </div>
        ) : validPoints.length === 0 ? (
          <div className="empty" style={{ height: 220, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            No samples returned for {timelineService} ({timelineMetric}) in last {timelineWindow}m
          </div>
        ) : (
          <div style={{ width: '100%', height: 230 }}>
            <ResponsiveContainer>
              <LineChart data={timeline.points}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} width={52} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                <Line type="monotone" dataKey="value" name={`${timelineMetric} (${timeline.unit || ''})`} stroke="#38bdf8" dot={false} connectNulls={false} strokeWidth={2} />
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
      </div>

      {/* SECTION 4 — TWO SUPPORTING CHARTS */}
      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title"><span>Anomalies by Service</span></div>
          {svcChart.length === 0 ? (
            <div className="empty" style={{ height: 160, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>No data</div>
          ) : (
            <div style={{ width: '100%', height: 160 }}>
              <ResponsiveContainer>
                <BarChart data={svcChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={34} />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                  <Bar dataKey="value" name="Anomalies" fill="#a78bfa" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-title"><span>Severity Distribution</span></div>
          <div style={{ width: '100%', height: 160 }}>
            <ResponsiveContainer>
              <BarChart data={sevChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={34} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                <Bar dataKey="value" name="Anomalies" radius={[4, 4, 0, 0]}>
                  {sevChart.map((d) => <Cell key={d.name} fill={SEV_COLOR[d.name] || '#38bdf8'} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* SECTION 5 — FULL-WIDTH RECENT ANOMALY EVENTS TABLE */}
      <div className="card mt">
        <div className="card-title">
          <span>Recent Anomaly Events ({total} matching)</span>
          <span className="dim mono" style={{ fontSize: 11 }}>Page {pageNo} / {totalPages}</span>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
          <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
            <Search size={13} style={{ position: 'absolute', left: 8, color: 'var(--text-dim)' }} />
            <input
              className="input"
              style={{ paddingLeft: 26 }}
              placeholder="Search metric or service..."
              aria-label="Search anomalies"
              value={filters.q || ''}
              onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
            />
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
          <select className="input" aria-label="Metric filter" value={filters.metric_or_event_key || ''} onChange={(e) => onFiltersChange({ ...filters, metric_or_event_key: e.target.value, offset: 0 })}>
            <option value="">All Metrics</option>
            {METRIC_OPTIONS.map((m) => <option key={m.key} value={m.key}>{m.key}</option>)}
          </select>
          <button type="button" className="btn btn-sm" onClick={resetFilters}>
            <RotateCcw size={12} /> Clear Filters
          </button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('detected_at')}>Detected <ArrowUpDown size={10} /></button></th>
                <th>Affected Service</th>
                <th>Metric / Category</th>
                <th>Expected</th>
                <th>Observed</th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('severity')}>Severity <ArrowUpDown size={10} /></button></th>
                <th>Incident</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.anomaly_id}>
                  <td className="dim" style={{ fontSize: 11 }}>{fmtTime(a.detected_at)}</td>
                  <td className="mono">{a.service_name || a.service_id || '—'}</td>
                  <td className="mono">{a.metric_or_event_key}</td>
                  <td className="mono">{a.baseline_value != null ? Number(a.baseline_value).toFixed(3) : 'N/A'}</td>
                  <td className="mono">{a.observed_value != null ? Number(a.observed_value).toFixed(3) : 'N/A'}</td>
                  <td><Badge value={a.severity} /></td>
                  <td className="mono">{a.incident_id ? `#${a.incident_id}` : '—'}</td>
                  <td>
                    <button type="button" className="btn btn-sm btn-primary" onClick={() => onSelectAnomaly && onSelectAnomaly(a.anomaly_id)}>
                      View Details
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={8} className="empty">No anomalies match the current filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="row mt" style={{ justifyContent: 'space-between', fontSize: 12 }}>
          <span className="dim">Showing {items.length} of {total}</span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="btn btn-sm" disabled={pageNo <= 1} onClick={() => onFiltersChange({ ...filters, offset: Math.max(0, offset - limit) })}>Prev</button>
            <button type="button" className="btn btn-sm" disabled={pageNo >= totalPages} onClick={() => onFiltersChange({ ...filters, offset: offset + limit })}>Next</button>
          </div>
        </div>
      </div>

      {/* SECTION 6 — ON-DEMAND INDIVIDUAL ANOMALY DETAILS DRAWER */}
      {(detailLoading || detailAnom) && (
        <aside className="card mt" aria-label="Anomaly details drawer" style={{ borderColor: '#38bdf8' }}>
          <div className="card-title">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              {detailAnom ? `Anomaly #${detailAnom.anomaly_id} — ${detailAnom.metric_or_event_key}` : 'Loading Anomaly Details...'}
              {detailAnom && <Badge value={detailAnom.severity} />}
            </span>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {selectedDetail?.incident?.incident_id && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onOpenIncident && onOpenIncident(selectedDetail.incident.incident_id)}>
                    View Incident #{selectedDetail.incident.incident_id}
                  </button>
                  {onOpenEvidence && (
                    <button type="button" className="btn btn-sm" onClick={() => onOpenEvidence(selectedDetail.incident.incident_id)}>
                      <FileSearch size={12} /> View Evidence
                    </button>
                  )}
                  <button type="button" className="btn btn-sm" onClick={() => onOpenRca && onOpenRca(selectedDetail.incident.incident_id)}>
                    <GitBranch size={12} /> View Root Cause
                  </button>
                </>
              )}
              {onCloseDetail && <button type="button" className="btn btn-sm" onClick={onCloseDetail}>Close</button>}
            </div>
          </div>

          {detailLoading ? (
            <div className="dim">Loading anomaly details...</div>
          ) : (
            <div style={{ fontSize: 12.5 }}>
              <div className="grid grid-3" style={{ gap: 10, marginBottom: 10 }}>
                <div><span className="dim">Anomaly ID:</span> <strong className="mono">#{detailAnom.anomaly_id}</strong></div>
                <div><span className="dim">Affected Service:</span> <strong className="mono">{detailAnom.service_name || '—'}</strong></div>
                <div><span className="dim">Detection Method:</span> <Badge value={detailAnom.detector_name} /></div>
                <div><span className="dim">Detected At:</span> <span className="mono">{fmtTime(detailAnom.detected_at)}</span></div>
                <div><span className="dim">Expected / Baseline:</span> <strong className="mono">{detailAnom.baseline_value != null ? detailAnom.baseline_value : 'N/A'}</strong></div>
                <div><span className="dim">Observed Value:</span> <strong className="mono">{detailAnom.observed_value != null ? detailAnom.observed_value : 'N/A'}</strong></div>
                <div><span className="dim">Difference:</span> <span className="mono">{selectedDetail.deviation != null ? selectedDetail.deviation : 'N/A'}</span></div>
                <div><span className="dim">Data Quality:</span> <Badge value={detailAnom.data_quality_status} /></div>
                <div><span className="dim">Related Incident:</span> {selectedDetail?.incident?.incident_id ? <strong className="mono">#{selectedDetail.incident.incident_id}</strong> : <span className="dim">None</span>}</div>
              </div>
              {detailAnom.explanation && (
                <div style={{ padding: 10, borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)' }}>
                  <strong>Summary:</strong> {detailAnom.explanation}
                </div>
              )}
            </div>
          )}
        </aside>
      )}
    </div>
  );
}
