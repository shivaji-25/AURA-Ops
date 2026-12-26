import React from 'react';
import {
  Activity, AlertTriangle, BarChart3, CheckCircle2, Database,
  ExternalLink, FileText, GitBranch, RefreshCw, Server, ShieldAlert, XCircle,
} from 'lucide-react';
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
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
        <div className="empty" style={{ height: 155, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Loading live metrics...
        </div>
      ) : !data || data.length === 0 ? (
        <div className="empty" style={{ height: 155, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Telemetry unavailable or insufficient data
        </div>
      ) : (
        <div style={{ width: '100%', height: 155 }}>
          <ResponsiveContainer>
            <AreaChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} width={44} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Area type="monotone" dataKey={dataKey} name={name} stroke={color} fill={color} fillOpacity={0.18} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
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
  user,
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
  onLogout,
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
  const recoveringCount = svcCounts?.recovering ?? svcs.filter((s) => s.health_status === 'RECOVERING').length;
  const unknownCount = svcCounts?.unknown ?? svcs.filter((s) => !s.health_status || s.health_status === 'UNKNOWN').length;

  const incidents = overviewActivity?.recent_incidents || data?.incidents || [];
  const incidentsTotal = overviewSummary?.incidents?.total ?? (typeof data?.incidentsTotal === 'number' ? data.incidentsTotal : incidents.length);
  const activeIncidentsCount = overviewSummary?.incidents?.active ?? overviewActivity?.totals?.open_incidents ?? incidents.filter((i) => i.status === 'OPEN').length;
  const activeCriticalCount = overviewSummary?.incidents?.active_critical ?? 0;

  const anomalies = overviewActivity?.recent_anomalies || data?.anomalies || [];
  const anomaliesTotal = overviewSummary?.anomalies?.total ?? (typeof data?.anomaliesTotal === 'number' ? data.anomaliesTotal : anomalies.length);
  const activeAnomaliesCount = overviewSummary?.anomalies?.active ?? 0;

  const invSum = overviewSummary?.invariants || data?.invariantsSummary || {};
  const approvals = overviewActivity?.pending_approvals || (data?.approvals || []).filter((a) => a.status === 'PENDING');
  const pendingApprovalsCount = overviewSummary?.approvals?.pending ?? overviewActivity?.totals?.pending_approvals ?? approvals.length;

  const ov = overviewMetrics || data?.telemetryOverview;
  const series = ov?.series || {};
  const mat = ov?.service_matrix || {};
  const deps = data?.healthStatus?.dependencies || {};
  const liveDeps = liveHealth?.dependencies || overviewSummary?.dependencies || {};
  const obsSrc = ov?.source_available || {};
  const lokiStatus = ov?.loki_status || (obsSrc.loki === false ? 'UNAVAILABLE' : (obsSrc.loki === true ? 'UP' : 'UNKNOWN'));

  const activeIncBySvc = {};
  incidents.filter((i) => i.status === 'OPEN').forEach((i) => {
    const sid = i.primary_service_id ?? i.service_id;
    if (sid) activeIncBySvc[sid] = (activeIncBySvc[sid] || 0) + 1;
  });
  svcs.forEach((s) => {
    if (typeof s.active_incidents === 'number' && liveByName[s.name]) {
      activeIncBySvc[s.service_id] = s.active_incidents;
    }
  });

  const liveLabel = backendUnavailable
    ? 'BACKEND UNREACHABLE'
    : !autoRefresh
      ? 'PAUSED'
      : liveConnection === 'live'
        ? 'LIVE 3s'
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
  const grafanaUrl = ov?.grafana_url || (
    overviewService && overviewService !== 'ALL'
      ? `${grafanaBase}?var-service=${encodeURIComponent(overviewService)}&from=now-${overviewWindow}m&to=now`
      : `${grafanaBase}?from=now-${overviewWindow}m&to=now`
  );
  const chartSvcLabel = overviewService === 'ALL' ? 'api-gateway' : overviewService;
  const dbPoolData = (series.db_pool || []).map((p) => ({
    ...p,
    value: p.utilization_pct != null ? p.utilization_pct : p.active,
  }));
  const dbPoolUsesPct = (series.db_pool || []).some((p) => p.utilization_pct != null);

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          Backend connection lost — unable to reach AURA-Ops FastAPI server. Displayed values may be stale; retrying automatically.
        </div>
      )}

      {/* SECTION A — HEADER */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>System Overview</span>
              <Badge value="SIMULATION_ONLY" />
              <Badge value={liveBadgeTone} label={liveLabel} />
            </div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Env: local-dev • Updated: {lastUpdated ? fmtTime(lastUpdated) : '—'} • User: {user?.username || 'viewer'} ({user?.role || 'VIEWER'})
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
                <option value={5}>Last 5m</option>
                <option value={15}>Last 15m</option>
                <option value={30}>Last 30m</option>
                <option value={60}>Last 1h</option>
                <option value={360}>Last 6h</option>
                <option value={1440}>Last 24h</option>
              </select>
            )}
            {onToggleAutoRefresh && (
              <button className="btn btn-sm" onClick={onToggleAutoRefresh}>
                Auto: {autoRefresh ? 'Live 3s' : 'OFF'}
              </button>
            )}
            <button className="btn btn-primary btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            <a className="btn btn-sm" href={grafanaUrl} target="_blank" rel="noreferrer">
              Open Grafana <ExternalLink size={12} />
            </a>
            {onLogout && <button className="btn btn-sm" onClick={onLogout}>Logout</button>}
          </div>
        </div>
      </div>

      {/* SECTION B — 8 DYNAMIC KPI CARDS */}
      <div className="grid grid-4">
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('services')}>
          <div className="card-title"><span>Total Services</span><Server size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{totalCount}</div>
          <div className="kpi-sub">{unknownCount} UNKNOWN{recoveringCount > 0 ? ` • ${recoveringCount} RECOVERING` : ''}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('services')}>
          <div className="card-title"><span>Healthy Services (UP)</span><CheckCircle2 size={15} color="#22c55e" /></div>
          <div className="kpi-val" style={{ color: '#22c55e' }}>{upCount} / {totalCount || 9}</div>
          <div className="kpi-sub">{unknownCount} UNKNOWN (no fresh/missing)</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('services')}>
          <div className="card-title"><span>Down Services</span><XCircle size={15} color={downCount > 0 ? '#ef4444' : '#64748b'} /></div>
          <div className="kpi-val" style={{ color: downCount > 0 ? '#ef4444' : 'var(--text)' }}>{downCount}</div>
          <div className="kpi-sub">{downCount > 0 ? 'Confirmed health failures' : 'All monitored targets reachable'}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('services')}>
          <div className="card-title"><span>Degraded Services</span><AlertTriangle size={15} color={degradedCount > 0 ? '#f59e0b' : '#64748b'} /></div>
          <div className="kpi-val" style={{ color: degradedCount > 0 ? '#f59e0b' : 'var(--text)' }}>{degradedCount}</div>
          <div className="kpi-sub">{degradedCount > 0 ? 'Sustained threshold breach' : 'Latency & error thresholds normal'}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('incidents')}>
          <div className="card-title"><span>Active Incidents</span><AlertTriangle size={15} color="#f59e0b" /></div>
          <div className="kpi-val">{activeIncidentsCount}</div>
          <div className="kpi-sub">{incidentsTotal} total • {activeCriticalCount} critical</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('anomalies')}>
          <div className="card-title"><span>Detected Anomalies</span><Activity size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{anomaliesTotal}</div>
          <div className="kpi-sub">{activeAnomaliesCount > 0 ? `${activeAnomaliesCount} active • ` : ''}Threshold, Z-Score, IF &amp; Invariants</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('invariants')}>
          <div className="card-title"><span>Behavioral Coverage</span><ShieldAlert size={15} color="#a78bfa" /></div>
          <div className="kpi-val">{invSum.conclusive_coverage_pct ?? 0}%</div>
          <div className="kpi-sub">{invSum.live_conclusive_count ?? 0}/{invSum.total_registered ?? 11} conclusive invariants</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit' }} onClick={() => onNavigate('approvals')}>
          <div className="card-title"><span>Pending Approvals</span><AlertTriangle size={15} color="#a855f7" /></div>
          <div className="kpi-val">{pendingApprovalsCount}</div>
          <div className="kpi-sub">SIMULATION_ONLY human gate</div>
        </button>
      </div>

      {/* SECTION C — REAL-TIME PERFORMANCE CHARTS */}
      <div className="grid grid-2 mt">
        <MetricMiniChart title={`CPU Utilization (${chartSvcLabel})`} data={series.cpu_pct} name="CPU %" unit="%" color="#38bdf8" loading={metricsLoading} />
        <MetricMiniChart title={`JVM Memory Utilization (${chartSvcLabel})`} data={series.jvm_heap_mb} name="Heap Used" unit="MB" color="#a855f7" loading={metricsLoading} />
        <MetricMiniChart title={`HTTP Request Throughput (${chartSvcLabel})`} data={series.http_request_rate} name="Throughput" unit="req/s" color="#22c55e" loading={metricsLoading} />
        <MetricMiniChart title={`P95 API Response Latency (${chartSvcLabel})`} data={series.http_latency_p95_ms} name="P95 Latency" unit="ms" color="#f59e0b" loading={metricsLoading} />
        <MetricMiniChart title={`HTTP Error Rate (${chartSvcLabel})`} data={series.http_error_ratio_pct} name="Error Ratio" unit="%" color="#ef4444" loading={metricsLoading} />
        <MetricMiniChart
          title={`Database Connection Pool (${ov?.db_pool_service || 'booking-service'})`}
          data={dbPoolData}
          name={dbPoolUsesPct ? 'Utilization %' : 'Active Conns'}
          unit={dbPoolUsesPct ? '%' : 'conns'}
          color="#14b8a6"
          loading={metricsLoading}
        />
      </div>

      {/* SECTION D — LIVE SERVICE HEALTH MATRIX */}
      <div className="card mt">
        <div className="card-title">
          <span>Service Health Matrix</span>
          <button className="btn btn-sm" onClick={() => onNavigate('services')}>Full Topology</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Service</th><th>Health</th><th>CPU</th><th>Memory</th><th>Req/s</th><th>P95 Latency</th><th>Errors</th><th>Active Inc</th><th>Last Checked</th><th>Details</th>
              </tr>
            </thead>
            <tbody>
              {svcs.map((s) => {
                const m = mat[s.name] || {};
                const lastTs = s.last_checked_at || s.last_success_at || s.last_seen_at;
                return (
                  <tr key={s.service_id || s.name}>
                    <td className="mono" style={{ fontWeight: 600 }}>{s.name}</td>
                    <td><Badge value={s.health_status} /></td>
                    <td className="mono">{m.cpu_pct != null ? `${m.cpu_pct}%` : 'N/A'}</td>
                    <td className="mono">{m.heap_mb != null ? `${m.heap_mb} MB` : 'N/A'}</td>
                    <td className="mono">{m.req_rate != null ? m.req_rate : 'N/A'}</td>
                    <td className="mono">{m.p95_ms != null ? `${m.p95_ms} ms` : 'N/A'}</td>
                    <td className="mono">{m.error_ratio_pct != null ? `${m.error_ratio_pct}%` : 'N/A'}</td>
                    <td className="mono">{activeIncBySvc[s.service_id] || 0}</td>
                    <td className="dim">{lastTs ? fmtTime(lastTs) : '—'}</td>
                    <td>
                      <button
                        className="btn btn-sm"
                        onClick={() => (onSelectService ? onSelectService(s.service_id) : onNavigate('services'))}
                      >
                        View Details
                      </button>
                    </td>
                  </tr>
                );
              })}
              {svcs.length === 0 && <tr><td colSpan={10} className="empty">Connect to load registered services.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTIONS E & F — RECENT INCIDENTS & RECENT ANOMALIES */}
      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title">
            <span>Recent Incidents</span>
            <button className="btn btn-sm" onClick={() => onNavigate('incidents')}>View All Incidents</button>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>ID</th><th>Service</th><th>Severity</th><th>Status</th><th>Detected</th><th></th></tr></thead>
              <tbody>
                {incidents.slice(0, 6).map((inc) => (
                  <tr key={inc.incident_id}>
                    <td className="mono">#{inc.incident_id}</td>
                    <td className="mono">{inc.service_name || (inc.primary_service_id ? `#${inc.primary_service_id}` : '—')}</td>
                    <td><Badge value={inc.severity} /></td>
                    <td><Badge value={inc.status} /></td>
                    <td className="dim">{fmtTime(inc.started_at)}</td>
                    <td>
                      <button
                        className="btn btn-sm"
                        onClick={() => (onSelectIncident ? onSelectIncident(inc.incident_id) : onNavigate('incidents'))}
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
                {incidents.length === 0 && <tr><td colSpan={6} className="empty">No incidents recorded.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-title">
            <span>Recent Anomalies</span>
            <button className="btn btn-sm" onClick={() => onNavigate('anomalies')}>View All Anomalies</button>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Service</th><th>Metric</th><th>Detector</th><th>Value</th><th>Severity</th><th>Time</th></tr></thead>
              <tbody>
                {anomalies.slice(0, 6).map((a) => (
                  <tr key={a.anomaly_id}>
                    <td className="mono">{a.service_name || (a.service_id ? `#${a.service_id}` : '—')}</td>
                    <td className="mono" style={{ maxWidth: 160, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{a.metric_or_event_key}</td>
                    <td><Badge value={a.detector_name} /></td>
                    <td className="mono">{a.observed_value != null ? Number(a.observed_value).toFixed(2) : 'N/A'}</td>
                    <td><Badge value={a.severity} /></td>
                    <td className="dim">{fmtTime(a.detected_at)}</td>
                  </tr>
                ))}
                {anomalies.length === 0 && <tr><td colSpan={6} className="empty">No anomalies recorded yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* SECTIONS G, H & I — DEPENDENCIES, PENDING APPROVALS & RECENT ERRORS */}
      <div className="grid grid-3 mt">
        {/* SECTION G — SYSTEM DEPENDENCIES */}
        <div className="card">
          <div className="card-title">
            <span>System Dependencies</span>
            <a className="btn btn-sm" href={grafanaUrl} target="_blank" rel="noreferrer">
              Open Dashboard <ExternalLink size={12} />
            </a>
          </div>
          {!data?.healthStatus && !ov && !liveHealth && !overviewSummary ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <div key={n} style={{ height: 28, borderRadius: 6, background: 'var(--bg-elev)', opacity: 0.6 }} />
              ))}
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {[
                { name: 'FastAPI', icon: Server, status: backendUnavailable ? 'DOWN' : (liveDeps.backend?.status || (data?.healthStatus?.status === 'ok' ? 'UP' : (data?.healthStatus ? 'DEGRADED' : 'UNKNOWN'))), ts: liveDeps.backend?.last_checked_at },
                { name: 'MySQL', icon: Database, status: liveDeps.mysql?.status || (deps.mysql === 'ok' ? 'UP' : (deps.mysql ? 'DOWN' : 'UNKNOWN')), ts: liveDeps.mysql?.last_checked_at },
                { name: 'Prometheus', icon: Activity, status: liveDeps.prometheus?.status || (obsSrc.prometheus === true ? 'UP' : (obsSrc.prometheus === false ? 'DOWN' : (deps.prometheus === 'ok' ? 'UP' : 'UNKNOWN'))), ts: liveDeps.prometheus?.last_checked_at },
                { name: 'Grafana', icon: BarChart3, status: liveDeps.grafana?.status || (obsSrc.grafana === true ? 'UP' : (obsSrc.grafana === false ? 'DOWN' : 'UNKNOWN')), ts: liveDeps.grafana?.last_checked_at },
                { name: 'Loki', icon: FileText, status: liveDeps.loki?.status || (obsSrc.loki === true ? 'UP' : (obsSrc.loki === false ? 'DOWN' : (deps.loki === 'ok' ? 'UP' : 'UNKNOWN'))), ts: liveDeps.loki?.last_checked_at },
                { name: 'Tempo', icon: GitBranch, status: liveDeps.tempo?.status || (obsSrc.tempo === true ? 'UP' : (obsSrc.tempo === false ? 'DOWN' : (deps.tempo === 'ok' ? 'UP' : 'UNKNOWN'))), ts: liveDeps.tempo?.last_checked_at },
                ...(liveDeps.alloy ? [{ name: 'Grafana Alloy', icon: Activity, status: liveDeps.alloy.status, ts: liveDeps.alloy.last_checked_at }] : []),
                ...(liveDeps['otel-collector'] ? [{ name: 'OTel Collector', icon: GitBranch, status: liveDeps['otel-collector'].status, ts: liveDeps['otel-collector'].last_checked_at }] : []),
              ].map((dep) => {
                const Icon = dep.icon;
                return (
                  <div
                    key={dep.name}
                    style={{
                      display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                      padding: '6px 10px', borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)',
                    }}
                    title={dep.ts ? `Last checked: ${fmtTime(dep.ts)}` : undefined}
                  >
                    <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 500, color: 'var(--text)' }}>
                      <Icon size={14} color="#94a3b8" />
                      {dep.name}
                    </span>
                    <Badge value={dep.status} />
                  </div>
                );
              })}
            </div>
          )}
          <div className="dim" style={{ fontSize: 11, marginTop: 10 }}>
            Last checked: {liveHealth?.snapshot_at ? fmtTime(liveHealth.snapshot_at) : (ov?.checked_at ? fmtTime(ov.checked_at) : '—')}
          </div>
        </div>

        {/* SECTION H — PENDING APPROVALS */}
        <div className="card">
          <div className="card-title">
            <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              Pending Approvals
              <Badge value={pendingApprovalsCount > 0 ? 'PENDING' : 'NEUTRAL'} label={String(pendingApprovalsCount)} />
            </span>
            <button className="btn btn-sm" onClick={() => onNavigate('approvals')}>Open Approval Center</button>
          </div>
          {approvals.length === 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '26px 12px', gap: 8, color: 'var(--text-muted)' }}>
              <CheckCircle2 size={28} color="#22c55e" />
              <div style={{ fontWeight: 500, color: 'var(--text)' }}>No pending approvals</div>
              <div className="dim" style={{ fontSize: 11 }}>SIMULATION_ONLY human gate clear</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {approvals.slice(0, 5).map((a) => (
                <div
                  key={a.approval_id}
                  style={{
                    padding: '8px 10px', borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)',
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div className="mono" style={{ fontSize: 12, fontWeight: 600, color: 'var(--text)' }}>
                      {a.action_code || a.recommendation_uid || a.approval_uid}
                    </div>
                    <div className="dim" style={{ fontSize: 11 }}>
                      {a.target_service || `Incident #${a.incident_id}`} • {fmtTime(a.created_at || a.expires_at)}
                    </div>
                  </div>
                  <Badge value={a.risk_level || 'MEDIUM'} />
                </div>
              ))}
            </div>
          )}
        </div>

        {/* SECTION I — RECENT APPLICATION ERRORS */}
        <div className="card">
          <div className="card-title">
            <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              Recent Application Errors
              {lokiStatus === 'UP' && (
                <Badge value={(ov?.recent_errors || []).length > 0 ? 'FAILED' : 'NEUTRAL'} label={String((ov?.recent_errors || []).length)} />
              )}
              <span className="dim mono" style={{ fontSize: 11 }}>{overviewWindow}m</span>
            </span>
            <button className="btn btn-sm" onClick={() => onNavigate('evidence')}>View All Logs</button>
          </div>
          {!ov ? (
            <div style={{ height: 120, borderRadius: 8, background: 'var(--bg-elev)', opacity: 0.6 }} />
          ) : lokiStatus === 'UNAVAILABLE' ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '26px 12px', gap: 8, color: 'var(--amber)' }}>
              <AlertTriangle size={26} color="#f59e0b" />
              <div style={{ fontWeight: 600 }}>Log data unavailable</div>
              <div className="dim" style={{ fontSize: 11 }}>Loki backend unreachable</div>
            </div>
          ) : lokiStatus === 'QUERY_FAILED' ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '26px 12px', gap: 8, color: 'var(--red)' }}>
              <XCircle size={26} color="#ef4444" />
              <div style={{ fontWeight: 600 }}>Log query failed</div>
              <div className="dim" style={{ fontSize: 11 }}>Loki returned an error for this query</div>
            </div>
          ) : (ov.recent_errors || []).length === 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '26px 12px', gap: 8, color: 'var(--text-muted)' }}>
              <CheckCircle2 size={26} color="#22c55e" />
              <div style={{ textAlign: 'center', color: 'var(--text)' }}>No matching ERROR logs in the selected window.</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {ov.recent_errors.slice(0, 5).map((err, idx) => (
                <div
                  key={idx}
                  style={{
                    padding: '8px 10px', borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 3, gap: 6 }}>
                    <span className="mono" style={{ fontWeight: 600, color: 'var(--accent)' }}>{err.service}</span>
                    <span className="dim">{fmtTime(err.observed_at)}</span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {err.message}
                  </div>
                  {err.trace_id && (
                    <div className="mono dim" style={{ fontSize: 10, marginTop: 2 }}>trace_id: {err.trace_id}</div>
                  )}
                </div>
              ))}
            </div>
          )}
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
