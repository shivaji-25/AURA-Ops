import React from 'react';
import {
  Activity, AlertTriangle, BarChart3, CheckCircle2, Clock, Database,
  ExternalLink, FileText, GitBranch, RefreshCw, Server, XCircle,
} from 'lucide-react';
import {
  Area, AreaChart, CartesianGrid, ComposedChart, Legend, Line,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

const MONITORED_CHART_SERVICES = [
  'api-gateway',
  'auth-service',
  'catalog-service',
  'booking-service',
  'payment-service',
  'notification-service',
  'admin-service',
];

function MetricMiniChart({ title, data, dataKey = 'value', name = 'Value', unit = '', color = '#38bdf8', loading = false }) {
  return (
    <div className="card">
      <div className="card-title"><span>{title}</span><span className="dim mono" style={{ fontSize: 11 }}>{unit}</span></div>
      {loading && (!data || data.length === 0) ? (
        <div className="empty" style={{ height: 180, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Loading live metrics...
        </div>
      ) : !data || data.length === 0 ? (
        <div className="empty" style={{ height: 180, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Telemetry unavailable or insufficient data
        </div>
      ) : (
        <div style={{ width: '100%', height: 180 }}>
          <ResponsiveContainer>
            <AreaChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} width={46} />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Area
                type="monotone"
                dataKey={dataKey}
                name={name}
                stroke={color}
                fill={color}
                fillOpacity={0.18}
                connectNulls={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function DualRateErrorChart({ title, reqData = [], errData = [], loading = false }) {
  const merged = React.useMemo(() => {
    const map = new Map();
    (reqData || []).forEach((p) => {
      map.set(p.ts, { ts: p.ts, req_rate: p.value, error_pct: null });
    });
    (errData || []).forEach((p) => {
      const existing = map.get(p.ts) || { ts: p.ts, req_rate: null, error_pct: null };
      existing.error_pct = p.value;
      map.set(p.ts, existing);
    });
    return Array.from(map.values()).sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  }, [reqData, errData]);

  return (
    <div className="card">
      <div className="card-title"><span>{title}</span><span className="dim mono" style={{ fontSize: 11 }}>req/s | %</span></div>
      {loading && merged.length === 0 ? (
        <div className="empty" style={{ height: 180, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Loading live metrics...
        </div>
      ) : merged.length === 0 ? (
        <div className="empty" style={{ height: 180, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Telemetry unavailable or insufficient data
        </div>
      ) : (
        <div style={{ width: '100%', height: 180 }}>
          <ResponsiveContainer>
            <ComposedChart data={merged}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
              <YAxis yAxisId="left" tick={{ fontSize: 10 }} width={42} />
              <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10 }} width={40} unit="%" />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Area yAxisId="left" type="monotone" dataKey="req_rate" name="Requests/s" stroke="#22c55e" fill="#22c55e" fillOpacity={0.14} connectNulls={false} />
              <Line yAxisId="right" type="monotone" dataKey="error_pct" name="Error Rate %" stroke="#ef4444" strokeWidth={2} dot={false} connectNulls={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function deriveOverallHealth({ backendUnavailable, overviewSummary, upCount, downCount, degradedCount, unknownCount, totalCount, activeCriticalCount }) {
  if (backendUnavailable) return 'UNKNOWN';
  if (overviewSummary?.overall_health) return overviewSummary.overall_health;
  if (totalCount === 0 || unknownCount === totalCount) return 'UNKNOWN';
  if (downCount > 0 || activeCriticalCount > 0) return 'CRITICAL';
  if (degradedCount > 0 || unknownCount > 0) return 'DEGRADED';
  if (upCount === totalCount) return 'HEALTHY';
  return 'UNKNOWN';
}

export function OverviewPage({
  data,
  liveHealth = null,
  liveConnection = 'idle',
  overviewSummary = null,
  overviewActivity = null,
  overviewMetrics = null,
  metricsLoading = false,
  backendUnavailable = false,
  overviewService = 'api-gateway',
  overviewWindow = 15,
  autoRefresh = true,
  lastUpdated = null,
  onServiceChange,
  onWindowChange,
  onToggleAutoRefresh,
  onRefresh,
  onSelectIncident,
  onSelectService,
  onNavigate,
}) {
  const baseSvcs = data?.services || [];
  const liveByName = {};
  (liveHealth?.items || []).forEach((item) => {
    liveByName[item.service_name || item.name] = item;
  });
  const svcs = baseSvcs.length > 0
    ? baseSvcs.map((s) => (liveByName[s.name] ? { ...s, ...liveByName[s.name] } : s))
    : (liveHealth?.items || []);

  const svcCounts = liveHealth?.counts || overviewSummary?.services;
  const totalCount = svcCounts?.total ?? svcs.length;
  const upCount = svcCounts?.healthy ?? svcs.filter((s) => s.health_status === 'UP').length;
  const downCount = svcCounts?.down ?? svcs.filter((s) => s.health_status === 'DOWN').length;
  const degradedCount = svcCounts?.degraded ?? svcs.filter((s) => s.health_status === 'DEGRADED').length;
  const unknownCount = svcCounts?.unknown ?? svcs.filter((s) => !s.health_status || s.health_status === 'UNKNOWN').length;

  const activeIncidentsList = overviewActivity?.active_incidents
    || (overviewActivity?.recent_incidents || data?.incidents || []).filter((i) => !['RESOLVED', 'CLOSED'].includes(String(i.status || '').toUpperCase()));
  const activeIncidentsCount = overviewSummary?.incidents?.active_operational
    ?? overviewSummary?.incidents?.active
    ?? overviewActivity?.totals?.open_incidents
    ?? activeIncidentsList.length;
  const activeCriticalCount = overviewSummary?.incidents?.active_critical_operational
    ?? overviewSummary?.incidents?.active_critical
    ?? activeIncidentsList.filter((i) => i.severity === 'CRITICAL').length;

  const anomaliesInWindow = overviewSummary?.anomalies?.in_window;
  const anomaliesTotal = overviewSummary?.anomalies?.total ?? (typeof data?.anomaliesTotal === 'number' ? data.anomaliesTotal : 0);
  const anomaliesDisplay = anomaliesInWindow != null ? anomaliesInWindow : anomaliesTotal;

  const ov = overviewMetrics || data?.telemetryOverview;
  const series = ov?.series || {};
  const mat = ov?.service_matrix || {};
  const gwMat = mat['api-gateway'] || {};
  const apiLatencyMs = gwMat.p95_ms;
  const httpErrorPct = gwMat.error_ratio_pct;

  const deps = data?.healthStatus?.dependencies || {};
  const liveDeps = liveHealth?.dependencies || overviewSummary?.dependencies || {};
  const obsSrc = ov?.source_available || {};

  const overallHealth = deriveOverallHealth({
    backendUnavailable,
    overviewSummary,
    upCount,
    downCount,
    degradedCount,
    unknownCount,
    totalCount,
    activeCriticalCount,
  });

  const liveLabel = backendUnavailable
    ? 'DISCONNECTED'
    : !autoRefresh
      ? 'PAUSED'
      : liveConnection === 'live'
        ? 'LIVE'
        : liveConnection === 'stale'
          ? 'STALE'
          : liveConnection === 'disconnected'
            ? 'RECONNECTING'
            : 'CONNECTING';
  const liveBadgeTone = backendUnavailable
    ? 'DOWN'
    : !autoRefresh
      ? 'UNKNOWN'
      : liveConnection === 'live'
        ? 'UP'
        : liveConnection === 'stale'
          ? 'STALE'
          : liveConnection === 'disconnected'
            ? 'DOWN'
            : 'UNKNOWN';

  const grafanaBase = 'http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability';
  const grafanaUrl = ov?.grafana_url || `${grafanaBase}?var-service=${encodeURIComponent(overviewService)}&from=now-${overviewWindow}m&to=now`;
  const chartSvcLabel = overviewService === 'ALL' ? 'api-gateway' : overviewService;
  const windowLabel = overviewWindow >= 60 ? `${overviewWindow / 60}h` : `${overviewWindow}m`;

  const infraRows = [
    { name: 'FastAPI Backend', icon: Server, status: backendUnavailable ? 'DOWN' : (liveDeps.backend?.status || (data?.healthStatus?.status === 'ok' ? 'UP' : (data?.healthStatus ? 'DEGRADED' : 'UNKNOWN'))) },
    { name: 'MySQL', icon: Database, status: liveDeps.mysql?.status || (deps.mysql === 'ok' ? 'UP' : (deps.mysql ? 'DOWN' : 'UNKNOWN')) },
    { name: 'Prometheus', icon: Activity, status: liveDeps.prometheus?.status || (obsSrc.prometheus === true ? 'UP' : (obsSrc.prometheus === false ? 'DOWN' : (deps.prometheus === 'ok' ? 'UP' : 'UNKNOWN'))) },
    { name: 'Grafana', icon: BarChart3, status: liveDeps.grafana?.status || (obsSrc.grafana === true ? 'UP' : (obsSrc.grafana === false ? 'DOWN' : 'UNKNOWN')) },
    { name: 'Loki', icon: FileText, status: liveDeps.loki?.status || (obsSrc.loki === true ? 'UP' : (obsSrc.loki === false ? 'DOWN' : (deps.loki === 'ok' ? 'UP' : 'UNKNOWN'))) },
    { name: 'Tempo', icon: GitBranch, status: liveDeps.tempo?.status || (obsSrc.tempo === true ? 'UP' : (obsSrc.tempo === false ? 'DOWN' : (deps.tempo === 'ok' ? 'UP' : 'UNKNOWN'))) },
  ];

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          Backend disconnected — unable to reach AURA-Ops FastAPI server. Displayed data may be stale; CineBook service health is marked UNKNOWN until connectivity resumes.
        </div>
      )}

      {/* SECTION 1 — HEADER */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>System Overview</span>
              <Badge value={overallHealth} label={overallHealth} />
              <Badge value={liveBadgeTone} label={liveLabel} />
              <Badge value="SIMULATION_ONLY" />
            </div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Last updated: {lastUpdated ? fmtTime(lastUpdated) : '—'} • Window: Last {windowLabel}
              {overviewSummary?.overall_health_reason ? ` • ${overviewSummary.overall_health_reason}` : ''}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {onServiceChange && (
              <select className="input" value={overviewService} onChange={(e) => onServiceChange(e.target.value)} aria-label="Chart service">
                {MONITORED_CHART_SERVICES.map((name) => (
                  <option key={name} value={name}>{name}</option>
                ))}
              </select>
            )}
            {onWindowChange && (
              <select className="input" value={overviewWindow} onChange={(e) => onWindowChange(Number(e.target.value))} aria-label="Time range">
                <option value={15}>Last 15m</option>
                <option value={60}>Last 1h</option>
                <option value={360}>Last 6h</option>
                <option value={1440}>Last 24h</option>
              </select>
            )}
            {onToggleAutoRefresh && (
              <button type="button" className="btn btn-sm" onClick={onToggleAutoRefresh}>
                Auto: {autoRefresh ? 'ON' : 'OFF'}
              </button>
            )}
            <button type="button" className="btn btn-primary btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
          </div>
        </div>
      </div>

      {/* SECTION 2 — EXACTLY SIX SUMMARY KPI CARDS */}
      <div className="grid grid-3" data-testid="overview-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))' }}>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('services')}>
          <div className="card-title"><span>Service Health</span><CheckCircle2 size={15} color={downCount > 0 ? '#ef4444' : '#22c55e'} /></div>
          <div className="kpi-val" style={{ color: downCount > 0 ? '#ef4444' : (unknownCount === totalCount && totalCount > 0 ? 'var(--text)' : '#22c55e') }}>
            {upCount} / {totalCount}
          </div>
          <div className="kpi-sub">{downCount} DOWN • {degradedCount} DEGRADED • {unknownCount} UNKNOWN</div>
        </button>

        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('incidents')}>
          <div className="card-title"><span>Active Incidents</span><AlertTriangle size={15} color={activeIncidentsCount > 0 ? '#f59e0b' : '#64748b'} /></div>
          <div className="kpi-val">{activeIncidentsCount}</div>
          <div className="kpi-sub">Unresolved operational incidents</div>
        </button>

        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('incidents')}>
          <div className="card-title"><span>Critical Alerts</span><XCircle size={15} color={activeCriticalCount > 0 ? '#ef4444' : '#64748b'} /></div>
          <div className="kpi-val" style={{ color: activeCriticalCount > 0 ? '#ef4444' : 'var(--text)' }}>{activeCriticalCount}</div>
          <div className="kpi-sub">Active critical operational incidents</div>
        </button>

        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('anomalies')}>
          <div className="card-title"><span>Recent Anomalies</span><Activity size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{anomaliesDisplay}</div>
          <div className="kpi-sub">{anomaliesInWindow != null ? `Last ${windowLabel} (${anomaliesTotal} total)` : 'Recorded total'}</div>
        </button>

        <div className="card">
          <div className="card-title"><span>API Response Time</span><Clock size={15} color="#f59e0b" /></div>
          <div className="kpi-val">{apiLatencyMs != null ? `${apiLatencyMs} ms` : 'N/A'}</div>
          <div className="kpi-sub">api-gateway P95 latency</div>
        </div>

        <div className="card">
          <div className="card-title"><span>HTTP Error Rate</span><AlertTriangle size={15} color={httpErrorPct != null && httpErrorPct >= 5 ? '#ef4444' : '#64748b'} /></div>
          <div className="kpi-val" style={{ color: httpErrorPct != null && httpErrorPct >= 5 ? '#ef4444' : 'var(--text)' }}>
            {httpErrorPct != null ? `${httpErrorPct}%` : 'N/A'}
          </div>
          <div className="kpi-sub">api-gateway 5xx/4xx error ratio</div>
        </div>
      </div>

      {/* SECTIONS 3 — EXACTLY FOUR ESSENTIAL CHARTS (2x2) */}
      <div className="grid grid-2 mt">
        <MetricMiniChart title={`CPU Utilization — Process CPU (${chartSvcLabel})`} data={series.cpu_pct} name="Process CPU %" unit="%" color="#38bdf8" loading={metricsLoading} />
        <MetricMiniChart title={`Memory Usage — JVM Heap (${chartSvcLabel})`} data={series.jvm_heap_mb} name="JVM Heap Used" unit="MB" color="#a855f7" loading={metricsLoading} />
        <MetricMiniChart title={`API Response Time — P95 (${chartSvcLabel})`} data={series.http_latency_p95_ms} name="P95 Latency" unit="ms" color="#f59e0b" loading={metricsLoading} />
        <DualRateErrorChart title={`HTTP Request Rate & Error Rate (${chartSvcLabel})`} reqData={series.http_request_rate} errData={series.http_error_ratio_pct} loading={metricsLoading} />
      </div>

      {/* ROW 5 — SERVICE HEALTH TABLE | RECENT INCIDENTS */}
      <div className="grid grid-2 mt">
        {/* SECTION 4 — COMPACT LIVE SERVICE HEALTH TABLE */}
        <div className="card">
          <div className="card-title">
            <span>Service Health ({totalCount})</span>
            <button type="button" className="btn btn-sm" onClick={() => onNavigate('services')}>View All Services</button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th><th>Health</th><th>CPU</th><th>Memory</th><th>Response</th><th>Last Checked</th><th>Details</th>
                </tr>
              </thead>
              <tbody>
                {svcs.map((s) => {
                  const m = mat[s.name] || {};
                  const lastTs = s.last_checked_at || s.last_success_at || s.last_seen_at;
                  const status = backendUnavailable ? 'UNKNOWN' : (s.health_status || 'UNKNOWN');
                  return (
                    <tr key={s.service_id || s.name}>
                      <td className="mono" style={{ fontWeight: 600 }}>{s.name}</td>
                      <td>
                        <Badge value={status} />
                        {s.telemetry_freshness === 'STALE' && <span className="dim" style={{ fontSize: 10, marginLeft: 4 }}>STALE</span>}
                      </td>
                      <td className="mono">{m.cpu_pct != null ? `${m.cpu_pct}%` : 'N/A'}</td>
                      <td className="mono">{m.heap_mb != null ? `${m.heap_mb} MB` : 'N/A'}</td>
                      <td className="mono">{m.p95_ms != null ? `${m.p95_ms} ms` : 'N/A'}</td>
                      <td className="dim" style={{ fontSize: 11 }}>{lastTs ? fmtTime(lastTs) : '—'}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => (onSelectService ? onSelectService(s.service_id) : onNavigate('services'))}
                        >
                          Details
                        </button>
                      </td>
                    </tr>
                  );
                })}
                {svcs.length === 0 && <tr><td colSpan={7} className="empty">No registered services loaded.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>

        {/* SECTION 5 — RECENT ACTIVE INCIDENTS & ALERTS (Top 5) */}
        <div className="card">
          <div className="card-title">
            <span>Recent Incidents &amp; Alerts</span>
            <button type="button" className="btn btn-sm" onClick={() => onNavigate('incidents')}>View All Incidents</button>
          </div>
          {activeIncidentsList.length === 0 ? (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8, padding: '22px 12px', color: 'var(--text-muted)' }}>
              <CheckCircle2 size={18} color="#22c55e" />
              <span style={{ color: 'var(--text)' }}>No active operational incidents.</span>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>ID</th><th>Service</th><th>Problem</th><th>Severity</th><th>Status</th><th>Time</th><th></th></tr>
                </thead>
                <tbody>
                  {activeIncidentsList.slice(0, 5).map((inc) => (
                    <tr key={inc.incident_id}>
                      <td className="mono">#{inc.incident_id}</td>
                      <td className="mono">{inc.service_name || (inc.primary_service_id ? `#${inc.primary_service_id}` : '—')}</td>
                      <td style={{ maxWidth: 165, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={inc.title}>{inc.title || '—'}</td>
                      <td><Badge value={inc.severity} /></td>
                      <td><Badge value={inc.status} /></td>
                      <td className="dim" style={{ fontSize: 11 }}>{fmtTime(inc.started_at)}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => (onSelectIncident ? onSelectIncident(inc.incident_id) : onNavigate('incidents'))}
                        >
                          View / Resolve
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* SECTION 6 — COMPACT HORIZONTAL MONITORING INFRASTRUCTURE STATUS */}
      <div className="card mt">
        <div className="card-title" style={{ marginBottom: 8 }}>
          <span>Monitoring Infrastructure Status</span>
          <a className="btn btn-sm" href={grafanaUrl} target="_blank" rel="noreferrer">
            Open Grafana <ExternalLink size={12} />
          </a>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
          {infraRows.map((dep) => {
            const Icon = dep.icon;
            return (
              <div
                key={dep.name}
                style={{
                  display: 'flex', alignItems: 'center', gap: 8, padding: '7px 12px',
                  borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)',
                  flex: '1 1 155px', justifyContent: 'space-between',
                }}
              >
                <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, fontWeight: 500 }}>
                  <Icon size={13} color="#94a3b8" />
                  {dep.name}
                </span>
                <Badge value={dep.status} />
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export function ServiceHealthPage({ services, graph }) {
  const edges = graph?.edges || [];
  return (
    <div>
      <div className="card">
        <div className="card-title"><span>Monitored CineBook Components ({services.length})</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Service</th><th>Type</th><th>Port</th><th>Criticality</th><th>Health</th><th>Internal Only</th></tr></thead>
            <tbody>
              {services.map((s) => (
                <tr key={s.service_id || s.name}>
                  <td className="mono" style={{ fontWeight: 600 }}>{s.name}</td>
                  <td><Badge value={s.service_type} /></td>
                  <td className="mono">{s.port ?? '—'}</td>
                  <td><Badge value={s.criticality_tier} /></td>
                  <td><Badge value={s.health_status} /></td>
                  <td>{s.is_internal_only ? <Badge value="YES" label="INTERNAL" /> : <span className="dim">No</span>}</td>
                </tr>
              ))}
              {services.length === 0 && <tr><td colSpan={6} className="empty">No services loaded.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card mt">
        <div className="card-title">
          <span>Verified Dependency Edges ({edges.length}) — Direction: caller → dependency</span>
          <span className="badge badge-blue">catalog-service ↔ booking-service cycle handled</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Source (Caller)</th><th>Target (Dependency)</th><th>Protocol / Type</th><th>Relationship</th></tr></thead>
            <tbody>
              {edges.map((e, idx) => (
                <tr key={idx}>
                  <td className="mono">{e.source}</td>
                  <td className="mono">{e.target}</td>
                  <td>{e.protocol || e.type || 'HTTP'}</td>
                  <td><Badge value={e.relationship_kind || 'STATIC'} /></td>
                </tr>
              ))}
              {edges.length === 0 && <tr><td colSpan={4} className="empty">Dependency graph loaded from backend /api/v1/services/graph.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function IncidentsPage({ incidents, selectedIncidentId, onSelectIncident }) {
  return (
    <div className="card">
      <div className="card-title"><span>Incident Monitoring ({incidents.length})</span><span className="dim">Click an incident to inspect RCA, evidence &amp; diagnostics</span></div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Key</th><th>Title</th><th>Source</th><th>Severity</th><th>Status</th><th>Started</th><th></th></tr></thead>
          <tbody>
            {incidents.map((inc) => (
              <tr key={inc.incident_id} style={inc.incident_id === selectedIncidentId ? { background: 'var(--accent-soft)' } : undefined}>
                <td className="mono">#{inc.incident_id}</td>
                <td className="mono dim">{inc.incident_key}</td>
                <td>{inc.title}</td>
                <td><Badge value={inc.source} /></td>
                <td><Badge value={inc.severity} /></td>
                <td><Badge value={inc.status} /></td>
                <td className="dim">{fmtTime(inc.started_at)}</td>
                <td>
                  <button className="btn btn-sm" onClick={() => onSelectIncident(inc.incident_id)}>
                    {inc.incident_id === selectedIncidentId ? 'Selected' : 'Investigate'}
                  </button>
                </td>
              </tr>
            ))}
            {incidents.length === 0 && <tr><td colSpan={8} className="empty">No incidents found.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AnomaliesPage({ anomalies, models }) {
  return (
    <div>
      <div className="card">
        <div className="card-title"><span>Anomaly Timeline ({anomalies.length})</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Metric / Invariant</th><th>Signal Type</th><th>Detector</th><th>Severity</th><th>Score</th><th>Detected</th></tr></thead>
            <tbody>
              {anomalies.map((a) => (
                <tr key={a.anomaly_id}>
                  <td className="mono">#{a.anomaly_id}</td>
                  <td className="mono">{a.metric_or_event_key}</td>
                  <td><Badge value={a.signal_type} /></td>
                  <td><Badge value={a.detector_name} /></td>
                  <td><Badge value={a.severity} /></td>
                  <td className="mono">{a.anomaly_score ?? '—'}</td>
                  <td className="dim">{fmtTime(a.detected_at)}</td>
                </tr>
              ))}
              {anomalies.length === 0 && <tr><td colSpan={7} className="empty">No anomalies recorded yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card mt">
        <div className="card-title"><span>Isolation Forest Model Readiness</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Service</th><th>Status</th><th>Samples</th><th>Features</th></tr></thead>
            <tbody>
              {(models || []).map((m) => (
                <tr key={m.service_name}>
                  <td className="mono">{m.service_name}</td>
                  <td><Badge value={m.status} /></td>
                  <td className="mono">{m.sample_count ?? 0}</td>
                  <td className="mono">{(m.feature_order || []).length}</td>
                </tr>
              ))}
              {(!models || models.length === 0) && <tr><td colSpan={4} className="empty">No Isolation Forest metadata loaded.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
