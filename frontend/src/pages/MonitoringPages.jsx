import React from 'react';
import {
  Activity, AlertTriangle, BarChart3, CheckCircle2, Database,
  ExternalLink, FileText, GitBranch, RefreshCw, Server, ShieldAlert,
} from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

function MetricMiniChart({ title, data, dataKey = 'value', unit = '', color = '#38bdf8' }) {
  return (
    <div className="card">
      <div className="card-title"><span>{title}</span><span className="dim mono" style={{ fontSize: 11 }}>{unit}</span></div>
      {!data || data.length === 0 ? (
        <div className="empty" style={{ height: 150, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Telemetry unavailable or insufficient data
        </div>
      ) : (
        <div style={{ width: '100%', height: 150 }}>
          <ResponsiveContainer>
            <AreaChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} width={42} />
              <Tooltip />
              <Area type="monotone" dataKey={dataKey} stroke={color} fill={color} fillOpacity={0.18} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function OverviewPage({
  data,
  user,
  overviewService = 'api-gateway',
  overviewWindow = 15,
  autoRefresh = true,
  lastUpdated = null,
  onServiceChange,
  onWindowChange,
  onToggleAutoRefresh,
  onRefresh,
  onNavigate,
  onLogout,
}) {
  const svcs = data.services || [];
  const upCount = svcs.filter((s) => s.health_status === 'UP').length;
  const downCount = svcs.filter((s) => s.health_status === 'DOWN').length;
  const unknownCount = svcs.filter((s) => !s.health_status || s.health_status === 'UNKNOWN').length;
  const incidents = data.incidents || [];
  const incidentsTotal = typeof data.incidentsTotal === 'number' ? data.incidentsTotal : incidents.length;
  const anomalies = data.anomalies || [];
  const anomaliesTotal = typeof data.anomaliesTotal === 'number' ? data.anomaliesTotal : anomalies.length;
  const invSum = data.invariantsSummary || {};
  const violations = (data.invariantEvaluations || []).filter((e) => e.status === 'FAILED');
  const approvals = (data.approvals || []).filter((a) => a.status === 'PENDING');
  const ov = data.telemetryOverview;
  const series = ov?.series || {};
  const mat = ov?.service_matrix || {};
  const deps = data.healthStatus?.dependencies || {};
  const obsSrc = ov?.source_available || {};

  const activeIncBySvc = {};
  incidents.filter((i) => i.status === 'OPEN').forEach((i) => {
    if (i.primary_service_id) activeIncBySvc[i.primary_service_id] = (activeIncBySvc[i.primary_service_id] || 0) + 1;
  });

  return (
    <div>
      {/* SECTION A — HEADER */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16 }}>System Overview <Badge value="SIMULATION_ONLY" /></div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Env: local-dev • Updated: {lastUpdated ? fmtTime(lastUpdated) : '—'} • User: {user?.username || 'viewer'} ({user?.role || 'VIEWER'})
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {onServiceChange && (
              <select value={overviewService} onChange={(e) => onServiceChange(e.target.value)} aria-label="Chart service">
                {svcs.filter((s) => s.health_status === 'UP').map((s) => (
                  <option key={s.name} value={s.name}>{s.name}</option>
                ))}
                {svcs.filter((s) => s.health_status === 'UP').length === 0 && <option value="api-gateway">api-gateway</option>}
              </select>
            )}
            {onWindowChange && (
              <select value={overviewWindow} onChange={(e) => onWindowChange(Number(e.target.value))} aria-label="Time range">
                <option value={15}>Last 15m</option>
                <option value={60}>Last 1h</option>
                <option value={360}>Last 6h</option>
              </select>
            )}
            {onToggleAutoRefresh && (
              <button className="btn btn-sm" onClick={onToggleAutoRefresh}>
                Auto: {autoRefresh ? '30s ON' : 'OFF'}
              </button>
            )}
            <button className="btn btn-primary btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            {ov?.grafana_url && (
              <a className="btn btn-sm" href={ov.grafana_url} target="_blank" rel="noreferrer">
                Grafana <ExternalLink size={12} />
              </a>
            )}
            {onLogout && <button className="btn btn-sm" onClick={onLogout}>Logout</button>}
          </div>
        </div>
      </div>

      {/* SECTION B — KPI CARDS */}
      <div className="grid grid-3">
        <div className="card">
          <div className="card-title"><span>Registered Services</span><CheckCircle2 size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{svcs.length}</div>
          <div className="kpi-sub">{upCount} UP • {downCount} DOWN • {unknownCount} UNKNOWN (no exporter)</div>
        </div>
        <div className="card">
          <div className="card-title"><span>Healthy Services (UP)</span><CheckCircle2 size={15} color={downCount > 0 ? '#ef4444' : '#22c55e'} /></div>
          <div className="kpi-val">{upCount} / {svcs.length || 9}</div>
          <div className="kpi-sub">{unknownCount} UNKNOWN (no exporter){downCount > 0 ? ` • ${downCount} DOWN` : ''}</div>
        </div>
        <div className="card">
          <div className="card-title"><span>Incidents Tracked</span><AlertTriangle size={15} color="#f59e0b" /></div>
          <div className="kpi-val">{incidentsTotal}</div>
          <div className="kpi-sub">{incidents.filter((i) => i.status === 'OPEN').length} OPEN in recent window</div>
        </div>
        <div className="card">
          <div className="card-title"><span>Detected Anomalies</span><Activity size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{anomaliesTotal}</div>
          <div className="kpi-sub">Threshold, Z-Score, IF &amp; Invariants</div>
        </div>
        <div className="card">
          <div className="card-title"><span>Behavioral Coverage</span><ShieldAlert size={15} color="#a78bfa" /></div>
          <div className="kpi-val">{invSum.conclusive_coverage_pct ?? 0}%</div>
          <div className="kpi-sub">
            {invSum.live_conclusive_count ?? 0}/{invSum.total_registered ?? 11} conclusive • RO-DB {invSum.ro_evidence_enabled ? 'ON' : 'OFF'}
          </div>
        </div>
        <div className="card">
          <div className="card-title"><span>Pending Approvals</span><AlertTriangle size={15} color="#a855f7" /></div>
          <div className="kpi-val">{approvals.length}</div>
          <div className="kpi-sub">SIMULATION_ONLY human gate</div>
        </div>
      </div>

      {/* SECTION C — PERFORMANCE CHARTS */}
      <div className="grid grid-2 mt">
        <MetricMiniChart title={`CPU Utilization (${overviewService})`} data={series.cpu_pct} unit="%" color="#38bdf8" />
        <MetricMiniChart title={`JVM Heap Used (${overviewService})`} data={series.jvm_heap_mb} unit="MB" color="#a855f7" />
        <MetricMiniChart title={`HTTP Request Rate (${overviewService})`} data={series.http_request_rate} unit="req/s" color="#22c55e" />
        <MetricMiniChart title={`P95 Response Latency (${overviewService})`} data={series.http_latency_p95_ms} unit="ms" color="#f59e0b" />
        <MetricMiniChart title={`HTTP Error Ratio (${overviewService})`} data={series.http_error_ratio_pct} unit="%" color="#ef4444" />
        <MetricMiniChart title={`HikariCP Active (${ov?.db_pool_service || 'booking-service'})`} data={series.db_pool} dataKey="active" unit="conns" color="#14b8a6" />
      </div>

      {/* SECTION D — SERVICE HEALTH MATRIX */}
      <div className="card mt">
        <div className="card-title">
          <span>Service Health Matrix</span>
          <button className="btn btn-sm" onClick={() => onNavigate('services')}>Full Topology</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Service</th><th>Health</th><th>Port</th><th>CPU</th><th>Heap</th><th>Req/s</th><th>P95</th><th>Open Inc</th><th>Last Seen</th>
              </tr>
            </thead>
            <tbody>
              {svcs.map((s) => {
                const m = mat[s.name] || {};
                return (
                  <tr key={s.service_id || s.name}>
                    <td className="mono" style={{ fontWeight: 600 }}>{s.name}</td>
                    <td><Badge value={s.health_status} /></td>
                    <td className="mono dim">{s.port ? `:${s.port}` : 'internal'}</td>
                    <td className="mono">{m.cpu_pct != null ? `${m.cpu_pct}%` : '—'}</td>
                    <td className="mono">{m.heap_mb != null ? `${m.heap_mb} MB` : '—'}</td>
                    <td className="mono">{m.req_rate != null ? m.req_rate : '—'}</td>
                    <td className="mono">{m.p95_ms != null ? `${m.p95_ms} ms` : '—'}</td>
                    <td className="mono">{activeIncBySvc[s.service_id] || 0}</td>
                    <td className="dim">{s.last_seen_at ? fmtTime(s.last_seen_at) : '—'}</td>
                  </tr>
                );
              })}
              {svcs.length === 0 && <tr><td colSpan={9} className="empty">Connect to load registered services.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION F — THREE-COLUMN BOTTOM MONITORING CARDS */}
      <div className="grid grid-3 mt">
        {/* CARD 1 — SYSTEM DEPENDENCIES */}
        <div className="card">
          <div className="card-title">
            <span>System Dependencies</span>
            {ov?.grafana_url && (
              <a className="btn btn-sm" href={ov.grafana_url} target="_blank" rel="noreferrer">
                Open Dashboard <ExternalLink size={12} />
              </a>
            )}
          </div>
          {!data.healthStatus && !ov ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <div key={n} style={{ height: 28, borderRadius: 6, background: 'var(--bg-elev)', opacity: 0.6 }} />
              ))}
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {[
                { name: 'Backend', icon: Server, status: data.healthStatus?.status === 'ok' ? 'UP' : (data.healthStatus ? 'DEGRADED' : 'UNKNOWN') },
                { name: 'MySQL', icon: Database, status: deps.mysql === 'ok' ? 'UP' : (deps.mysql ? 'DOWN' : 'UNKNOWN') },
                { name: 'Prometheus', icon: Activity, status: obsSrc.prometheus === true ? 'UP' : (obsSrc.prometheus === false ? 'DOWN' : (deps.prometheus === 'ok' ? 'UP' : 'UNKNOWN')) },
                { name: 'Grafana', icon: BarChart3, status: obsSrc.grafana === true ? 'UP' : (obsSrc.grafana === false ? 'DOWN' : 'UNKNOWN') },
                { name: 'Loki', icon: FileText, status: obsSrc.loki === true ? 'UP' : (obsSrc.loki === false ? 'DOWN' : (deps.loki === 'ok' ? 'UP' : 'UNKNOWN')) },
                { name: 'Tempo', icon: GitBranch, status: obsSrc.tempo === true ? 'UP' : (obsSrc.tempo === false ? 'DOWN' : (deps.tempo === 'ok' ? 'UP' : 'UNKNOWN')) },
              ].map((dep) => {
                const Icon = dep.icon;
                return (
                  <div
                    key={dep.name}
                    style={{
                      display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                      padding: '6px 10px', borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)',
                    }}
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
            Last checked: {ov?.checked_at ? fmtTime(ov.checked_at) : (data.healthStatus?.checked_at ? fmtTime(data.healthStatus.checked_at) : '—')}
          </div>
        </div>

        {/* CARD 2 — PENDING APPROVALS */}
        <div className="card">
          <div className="card-title">
            <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              Pending Approvals
              <Badge value={approvals.length > 0 ? 'PENDING' : 'NEUTRAL'} label={String(approvals.length)} />
            </span>
            <button className="btn btn-sm" onClick={() => onNavigate('approvals')}>Open Approval Center</button>
          </div>
          {!data.approvals ? (
            <div style={{ height: 120, borderRadius: 8, background: 'var(--bg-elev)', opacity: 0.6 }} />
          ) : approvals.length === 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '26px 12px', gap: 8, color: 'var(--text-muted)' }}>
              <CheckCircle2 size={28} color="#22c55e" />
              <div style={{ fontWeight: 500, color: 'var(--text)' }}>No pending approvals</div>
              <div className="dim" style={{ fontSize: 11 }}>SIMULATION_ONLY human gate clear</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {approvals.slice(0, 4).map((a) => (
                <div
                  key={a.approval_id}
                  style={{
                    padding: '8px 10px', borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)',
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div className="mono" style={{ fontSize: 12, fontWeight: 600, color: 'var(--text)' }}>
                      {a.target_service || `Incident #${a.incident_id}`}
                    </div>
                    <div className="dim" style={{ fontSize: 11 }}>
                      {a.approval_uid} • {fmtTime(a.created_at || a.expires_at)}
                    </div>
                  </div>
                  <Badge value={a.risk_level || 'MEDIUM'} />
                </div>
              ))}
            </div>
          )}
        </div>

        {/* CARD 3 — RECENT APPLICATION ERRORS */}
        <div className="card">
          <div className="card-title">
            <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              Recent Application Errors
              {obsSrc.loki === true && (
                <Badge value={(ov?.recent_errors || []).length > 0 ? 'FAILED' : 'NEUTRAL'} label={String((ov?.recent_errors || []).length)} />
              )}
              <span className="dim mono" style={{ fontSize: 11 }}>{overviewWindow}m</span>
            </span>
            <button className="btn btn-sm" onClick={() => onNavigate('evidence')}>View Logs</button>
          </div>
          {!ov ? (
            <div style={{ height: 120, borderRadius: 8, background: 'var(--bg-elev)', opacity: 0.6 }} />
          ) : obsSrc.loki === false ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '26px 12px', gap: 8, color: 'var(--amber)' }}>
              <AlertTriangle size={26} color="#f59e0b" />
              <div style={{ fontWeight: 600 }}>Log data unavailable</div>
              <div className="dim" style={{ fontSize: 11 }}>Loki backend unreachable</div>
            </div>
          ) : (ov.recent_errors || []).length === 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '26px 12px', gap: 8, color: 'var(--text-muted)' }}>
              <CheckCircle2 size={26} color="#22c55e" />
              <div style={{ textAlign: 'center', color: 'var(--text)' }}>No application errors detected in the selected time window.</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {ov.recent_errors.slice(0, 4).map((err, idx) => (
                <div
                  key={idx}
                  style={{
                    padding: '8px 10px', borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 3 }}>
                    <span className="mono" style={{ fontWeight: 600, color: 'var(--accent)' }}>{err.service}</span>
                    <span className="dim">{fmtTime(err.observed_at)}</span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {err.message}
                  </div>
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
