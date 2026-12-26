import React, { useMemo, useState } from 'react';
import {
  Activity, AlertTriangle, CheckCircle2, Cpu, ExternalLink,
  HelpCircle, LayoutGrid, RefreshCw, RotateCcw, Server, Table2, XCircle, ZoomIn, ZoomOut,
} from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

const NODE_POS = {
  frontend: { x: 80, y: 150 },
  'api-gateway': { x: 240, y: 150 },
  'auth-service': { x: 430, y: 40 },
  'catalog-service': { x: 430, y: 115 },
  'booking-service': { x: 430, y: 190 },
  'payment-service': { x: 430, y: 265 },
  'admin-service': { x: 610, y: 75 },
  'notification-service': { x: 610, y: 215 },
  'mysql-db': { x: 750, y: 150 },
};

const STATUS_COLOR = {
  UP: '#22c55e',
  DEGRADED: '#f59e0b',
  DOWN: '#ef4444',
  UNKNOWN: '#64748b',
};

function PerfChart({ title, data, dataKey = 'value', unit = '', color = '#38bdf8' }) {
  return (
    <div className="card">
      <div className="card-title"><span>{title}</span><span className="dim mono" style={{ fontSize: 11 }}>{unit}</span></div>
      {!data || data.length === 0 ? (
        <div className="empty" style={{ height: 140, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Telemetry unavailable or N/A
        </div>
      ) : (
        <div style={{ width: '100%', height: 140 }}>
          <ResponsiveContainer>
            <AreaChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} width={40} />
              <Tooltip />
              <Area type="monotone" dataKey={dataKey} stroke={color} fill={color} fillOpacity={0.18} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function ServiceHealthPage({
  services = [],
  healthSummary = null,
  graph = null,
  selectedDetail = null,
  detailLoading = false,
  windowMinutes = 15,
  autoRefresh = true,
  lastUpdated = null,
  onWindowChange,
  onToggleAutoRefresh,
  onRefresh,
  onSelectService,
  onCloseDetail,
  onNavigate,
}) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [critFilter, setCritFilter] = useState('ALL');
  const [viewMode, setViewMode] = useState('table');
  const [zoom, setZoom] = useState(1);
  const [panX, setPanX] = useState(0);
  const [selectedGraphNode, setSelectedGraphNode] = useState(null);
  const [detailTab, setDetailTab] = useState('overview');
  const [logSeverity, setLogSeverity] = useState('ALL');

  const items = healthSummary?.items?.length ? healthSummary.items : services;
  const counts = healthSummary?.counts || {
    total: items.length,
    healthy: items.filter((s) => s.health_status === 'UP').length,
    degraded: items.filter((s) => s.health_status === 'DEGRADED').length,
    down: items.filter((s) => s.health_status === 'DOWN').length,
    unknown: items.filter((s) => !s.health_status || s.health_status === 'UNKNOWN').length,
  };

  const filtered = useMemo(() => {
    return items.filter((s) => {
      if (statusFilter !== 'ALL' && s.health_status !== statusFilter) return false;
      if (typeFilter !== 'ALL' && s.service_type !== typeFilter) return false;
      if (critFilter !== 'ALL' && s.criticality_tier !== critFilter) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        if (!s.name.toLowerCase().includes(q) && !String(s.port || '').includes(q)) return false;
      }
      return true;
    });
  }, [items, statusFilter, typeFilter, critFilter, search]);

  const edges = graph?.edges || [];
  const statusByName = useMemo(() => {
    const m = {};
    items.forEach((s) => { m[s.name] = s.health_status || 'UNKNOWN'; });
    return m;
  }, [items]);

  const resetFilters = () => {
    setSearch('');
    setStatusFilter('ALL');
    setTypeFilter('ALL');
    setCritFilter('ALL');
  };

  const detailSvc = selectedDetail?.service;
  const detailLogs = (selectedDetail?.logs?.entries || []).filter(
    (l) => logSeverity === 'ALL' || l.severity === logSeverity,
  );

  return (
    <div>
      {/* SECTION A — HEADER */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16 }}>Service Health &amp; Topology <Badge value="SIMULATION_ONLY" /></div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Env: local-dev • Updated: {lastUpdated ? fmtTime(lastUpdated) : (healthSummary?.checked_at ? fmtTime(healthSummary.checked_at) : '—')}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {onWindowChange && (
              <select value={windowMinutes} onChange={(e) => onWindowChange(Number(e.target.value))} aria-label="Service time range">
                <option value={15}>Last 15m</option>
                <option value={60}>Last 1h</option>
                <option value={360}>Last 6h</option>
              </select>
            )}
            {onToggleAutoRefresh && (
              <button className="btn btn-sm" onClick={onToggleAutoRefresh}>Auto: {autoRefresh ? '30s ON' : 'OFF'}</button>
            )}
            <button className="btn btn-primary btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            {healthSummary?.grafana_url && (
              <a className="btn btn-sm" href={healthSummary.grafana_url} target="_blank" rel="noreferrer">
                Open Grafana <ExternalLink size={12} />
              </a>
            )}
          </div>
        </div>
      </div>

      {/* SECTION B — 5 SUMMARY CARDS */}
      <div className="grid grid-4" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        <div className="card"><div className="card-title"><span>Total Services</span><Server size={15} color="#38bdf8" /></div><div className="kpi-val">{counts.total}</div></div>
        <div className="card"><div className="card-title"><span>Healthy (UP)</span><CheckCircle2 size={15} color="#22c55e" /></div><div className="kpi-val" style={{ color: '#22c55e' }}>{counts.healthy}</div></div>
        <div className="card"><div className="card-title"><span>Degraded</span><AlertTriangle size={15} color="#f59e0b" /></div><div className="kpi-val" style={{ color: '#f59e0b' }}>{counts.degraded}</div></div>
        <div className="card"><div className="card-title"><span>Down</span><XCircle size={15} color="#ef4444" /></div><div className="kpi-val" style={{ color: '#ef4444' }}>{counts.down}</div></div>
        <div className="card"><div className="card-title"><span>Unknown</span><HelpCircle size={15} color="#94a3b8" /></div><div className="kpi-val" style={{ color: '#94a3b8' }}>{counts.unknown}</div></div>
      </div>

      {/* SECTION C & D — FILTERS & DIRECTORY */}
      <div className="card mt">
        <div className="card-title">
          <span>Monitored CineBook Components ({filtered.length} / {items.length})</span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button className={`btn btn-sm ${viewMode === 'table' ? 'btn-primary' : ''}`} onClick={() => setViewMode('table')}><Table2 size={12} /> Table</button>
            <button className={`btn btn-sm ${viewMode === 'cards' ? 'btn-primary' : ''}`} onClick={() => setViewMode('cards')}><LayoutGrid size={12} /> Cards</button>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
          <input
            className="input"
            placeholder="Search service or port..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select className="input" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Status filter">
            <option value="ALL">All Statuses</option>
            <option value="UP">UP</option>
            <option value="DEGRADED">DEGRADED</option>
            <option value="DOWN">DOWN</option>
            <option value="UNKNOWN">UNKNOWN</option>
          </select>
          <select className="input" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} aria-label="Type filter">
            <option value="ALL">All Types</option>
            <option value="GATEWAY">GATEWAY</option>
            <option value="MICROSERVICE">MICROSERVICE</option>
            <option value="FRONTEND">FRONTEND</option>
            <option value="DATABASE">DATABASE</option>
          </select>
          <select className="input" value={critFilter} onChange={(e) => setCritFilter(e.target.value)} aria-label="Criticality filter">
            <option value="ALL">All Criticalities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
          </select>
          <button className="btn btn-sm" onClick={resetFilters}><RotateCcw size={12} /> Reset</button>
        </div>

        {viewMode === 'table' ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th><th>Status</th><th>Type</th><th>Port</th><th>CPU</th><th>Memory</th>
                  <th>Req/s</th><th>P95</th><th>Error %</th><th>Incidents</th><th>Last Observed</th><th>Details</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((s) => (
                  <tr key={s.service_id || s.name}>
                    <td className="mono" style={{ fontWeight: 600 }}>{s.name}</td>
                    <td><Badge value={s.health_status} /></td>
                    <td><Badge value={s.service_type} /></td>
                    <td className="mono">{s.port ?? '—'}</td>
                    <td className="mono">{s.cpu_pct != null ? `${s.cpu_pct}%` : 'N/A'}</td>
                    <td className="mono">{s.heap_mb != null ? `${s.heap_mb} MB` : 'N/A'}</td>
                    <td className="mono">{s.req_rate != null ? s.req_rate : 'N/A'}</td>
                    <td className="mono">{s.p95_ms != null ? `${s.p95_ms} ms` : 'N/A'}</td>
                    <td className="mono">{s.error_ratio_pct != null ? `${s.error_ratio_pct}%` : 'N/A'}</td>
                    <td className="mono">{s.active_incidents ?? 0}</td>
                    <td className="dim">{s.last_seen_at ? fmtTime(s.last_seen_at) : 'UNKNOWN'}</td>
                    <td>
                      <button
                        className="btn btn-sm btn-primary"
                        onClick={() => {
                          setSelectedGraphNode(s.name);
                          setDetailTab('overview');
                          onSelectService && onSelectService(s.service_id);
                        }}
                      >
                        View Details
                      </button>
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && <tr><td colSpan={12} className="empty">No matching services found.</td></tr>}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="grid grid-3">
            {filtered.map((s) => (
              <div key={s.service_id || s.name} className="card" style={{ background: 'var(--bg-elev)' }}>
                <div className="card-title">
                  <span className="mono" style={{ fontWeight: 700 }}>{s.name}</span>
                  <Badge value={s.health_status} />
                </div>
                <div className="dim" style={{ fontSize: 12, marginBottom: 8 }}>
                  {s.service_type} • :{s.port} • {s.criticality_tier}
                </div>
                <div className="mono" style={{ fontSize: 12, display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                  <span>CPU: {s.cpu_pct != null ? `${s.cpu_pct}%` : 'N/A'}</span>
                  <span>Heap: {s.heap_mb != null ? `${s.heap_mb} MB` : 'N/A'}</span>
                </div>
                <button
                  className="btn btn-sm btn-primary"
                  onClick={() => {
                    setSelectedGraphNode(s.name);
                    setDetailTab('overview');
                    onSelectService && onSelectService(s.service_id);
                  }}
                >
                  View Details
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* SECTION E — INTERACTIVE DEPENDENCY GRAPH */}
      <div className="card mt">
        <div className="card-title">
          <span>Interactive Service Dependency Graph ({edges.length} edges)</span>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
            <button className="btn btn-sm" onClick={() => setZoom((z) => Math.min(1.6, +(z + 0.15).toFixed(2)))} aria-label="Zoom in"><ZoomIn size={12} /></button>
            <button className="btn btn-sm" onClick={() => setZoom((z) => Math.max(0.7, +(z - 0.15).toFixed(2)))} aria-label="Zoom out"><ZoomOut size={12} /></button>
            <button className="btn btn-sm" onClick={() => setPanX((p) => p - 40)}>Pan L</button>
            <button className="btn btn-sm" onClick={() => setPanX((p) => p + 40)}>Pan R</button>
            <button className="btn btn-sm" onClick={() => { setZoom(1); setPanX(0); setSelectedGraphNode(null); }}>Reset Graph</button>
          </div>
        </div>
        <div style={{ overflow: 'auto', background: 'var(--bg-elev)', borderRadius: 8, border: '1px solid var(--border)', padding: 8 }}>
          <svg width="860" height="310" viewBox={`${-panX} 0 ${860 / zoom} ${310 / zoom}`} style={{ display: 'block', maxWidth: '100%' }}>
            <defs>
              <marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
                <path d="M0,0 L0,6 L7,3 z" fill="#64748b" />
              </marker>
            </defs>
            {edges.map((e, idx) => {
              const p1 = NODE_POS[e.source];
              const p2 = NODE_POS[e.target];
              if (!p1 || !p2) return null;
              const active = !selectedGraphNode || e.source === selectedGraphNode || e.target === selectedGraphNode;
              const offset = e.source === 'booking-service' && e.target === 'catalog-service' ? 12 : 0;
              return (
                <line
                  key={idx}
                  x1={p1.x + offset} y1={p1.y}
                  x2={p2.x + offset} y2={p2.y}
                  stroke={active ? '#38bdf8' : '#334155'}
                  strokeWidth={active ? 1.8 : 1}
                  strokeDasharray={e.is_optional ? '4 3' : undefined}
                  opacity={active ? 0.9 : 0.3}
                  markerEnd="url(#arrow)"
                />
              );
            })}
            {items.map((s) => {
              const pos = NODE_POS[s.name];
              if (!pos) return null;
              const col = STATUS_COLOR[s.health_status] || '#64748b';
              const isSel = selectedGraphNode === s.name;
              return (
                <g
                  key={s.name}
                  style={{ cursor: 'pointer' }}
                  onClick={() => {
                    setSelectedGraphNode(s.name);
                    setDetailTab('overview');
                    onSelectService && onSelectService(s.service_id);
                  }}
                >
                  <rect
                    x={pos.x - 56} y={pos.y - 16} width="112" height="32" rx="8"
                    fill="#0f172a" stroke={isSel ? '#38bdf8' : col} strokeWidth={isSel ? 2.5 : 1.5}
                  />
                  <circle cx={pos.x - 44} cy={pos.y} r="4" fill={col} />
                  <text x={pos.x - 34} y={pos.y + 4} fill="#e2e8f0" fontSize="10" fontFamily="monospace">
                    {s.name.replace('-service', '')}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
        <div className="dim" style={{ fontSize: 11, marginTop: 8, display: 'flex', gap: 14, flexWrap: 'wrap' }}>
          <span>● UP (Green)</span><span>● DEGRADED (Amber)</span><span>● DOWN (Red)</span><span>● UNKNOWN (Grey)</span>
          <span>• Cycle handled: catalog-service ↔ booking-service</span>
        </div>
      </div>

      {/* INDIVIDUAL SERVICE DETAILS PANEL (8 TABS) */}
      {(detailLoading || detailSvc) && (
        <div className="card mt" style={{ borderColor: '#38bdf8' }}>
          <div className="card-title">
            <span>{detailSvc ? `${detailSvc.name} — Service Details` : 'Loading Service Details...'}</span>
            <div style={{ display: 'flex', gap: 6 }}>
              {selectedDetail?.grafana_url && (
                <a className="btn btn-sm" href={selectedDetail.grafana_url} target="_blank" rel="noreferrer">
                  Open in Grafana <ExternalLink size={12} />
                </a>
              )}
              {onCloseDetail && <button className="btn btn-sm" onClick={onCloseDetail}>Close</button>}
            </div>
          </div>

          {detailLoading ? (
            <div className="dim">Loading telemetry, incidents, logs, and traces...</div>
          ) : (
            <>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 12 }}>
                {['overview', 'performance', 'dependencies', 'incidents', 'anomalies', 'logs', 'traces', 'history'].map((t) => (
                  <button
                    key={t}
                    className={`btn btn-sm ${detailTab === t ? 'btn-primary' : ''}`}
                    onClick={() => setDetailTab(t)}
                  >
                    {t.toUpperCase()}
                  </button>
                ))}
              </div>

              {detailTab === 'overview' && (
                <div className="grid grid-3">
                  <div><strong>Status:</strong> <Badge value={detailSvc.health_status} /></div>
                  <div><strong>Type / Port:</strong> <span className="mono">{detailSvc.service_type} :{detailSvc.port}</span></div>
                  <div><strong>Criticality:</strong> <Badge value={detailSvc.criticality_tier} /></div>
                  <div><strong>Gateway Route:</strong> <span className="mono">{detailSvc.gateway_route || 'internal-only'}</span></div>
                  <div><strong>Last Observed:</strong> <span>{detailSvc.last_seen_at ? fmtTime(detailSvc.last_seen_at) : 'UNKNOWN'}</span></div>
                  <div><strong>Prometheus Exporter:</strong> <span>{detailSvc.telemetry_sources?.prometheus || 'None (UNKNOWN)'}</span></div>
                </div>
              )}

              {detailTab === 'performance' && (
                <div className="grid grid-2">
                  <PerfChart title="CPU Utilization" data={selectedDetail.series?.cpu_pct} unit="%" color="#38bdf8" />
                  <PerfChart title="JVM Heap Used" data={selectedDetail.series?.jvm_heap_mb} unit="MB" color="#a855f7" />
                  <PerfChart title="Request Throughput" data={selectedDetail.series?.http_request_rate} unit="req/s" color="#22c55e" />
                  <PerfChart title="P95 Latency" data={selectedDetail.series?.http_latency_p95_ms} unit="ms" color="#f59e0b" />
                  <PerfChart title="HTTP Error Ratio" data={selectedDetail.series?.http_error_ratio_pct} unit="%" color="#ef4444" />
                  <PerfChart title="DB Pool Active" data={selectedDetail.series?.db_pool} dataKey="active" unit="conns" color="#14b8a6" />
                  <PerfChart title="Active JVM Threads" data={selectedDetail.series?.jvm_threads_live} unit="threads" color="#eab308" />
                </div>
              )}

              {detailTab === 'dependencies' && (
                <div className="grid grid-2">
                  <div>
                    <strong>Upstream Callers:</strong>
                    <div className="mono" style={{ marginTop: 6 }}>{(detailSvc.upstream_services || []).join(', ') || 'None'}</div>
                  </div>
                  <div>
                    <strong>Downstream Dependencies:</strong>
                    <div className="mono" style={{ marginTop: 6 }}>{(detailSvc.downstream_services || []).join(', ') || 'None'}</div>
                  </div>
                </div>
              )}

              {detailTab === 'incidents' && (
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>ID</th><th>Title</th><th>Severity</th><th>Status</th><th>Started</th><th></th></tr></thead>
                    <tbody>
                      {(selectedDetail.incidents || []).map((i) => (
                        <tr key={i.incident_id}>
                          <td className="mono">#{i.incident_id}</td>
                          <td>{i.title}</td>
                          <td><Badge value={i.severity} /></td>
                          <td><Badge value={i.status} /></td>
                          <td className="dim">{fmtTime(i.started_at)}</td>
                          <td>{onNavigate && <button className="btn btn-sm" onClick={() => onNavigate('incidents')}>View Incidents</button>}</td>
                        </tr>
                      ))}
                      {(selectedDetail.incidents || []).length === 0 && <tr><td colSpan={6} className="empty">No incidents for this service.</td></tr>}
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
                      {(selectedDetail.anomalies || []).length === 0 && <tr><td colSpan={7} className="empty">No anomalies for this service.</td></tr>}
                    </tbody>
                  </table>
                </div>
              )}

              {detailTab === 'logs' && (
                <div>
                  <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
                    <select className="input" value={logSeverity} onChange={(e) => setLogSeverity(e.target.value)}>
                      <option value="ALL">All Severities</option>
                      <option value="ERROR">ERROR</option>
                      <option value="WARN">WARN</option>
                      <option value="INFO">INFO</option>
                    </select>
                  </div>
                  {selectedDetail.logs?.source_available === false ? (
                    <div className="empty">Log data unavailable (Loki unreachable).</div>
                  ) : detailLogs.length === 0 ? (
                    <div className="empty">No matching logs in the selected window ({windowMinutes}m).</div>
                  ) : (
                    <div className="table-wrap">
                      <table>
                        <thead><tr><th>Time</th><th>Severity</th><th>Trace ID</th><th>Message (Redacted)</th></tr></thead>
                        <tbody>
                          {detailLogs.map((l, idx) => (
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
                  )}
                </div>
              )}

              {detailTab === 'traces' && (
                selectedDetail.traces?.source_available === false ? (
                  <div className="empty">Trace data unavailable (Tempo unreachable).</div>
                ) : (selectedDetail.traces?.items || []).length === 0 ? (
                  <div className="empty">No recent traces for {detailSvc.name} in {windowMinutes}m.</div>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Trace ID</th><th>Root Operation</th><th>Duration (ms)</th></tr></thead>
                      <tbody>
                        {selectedDetail.traces.items.map((t, idx) => (
                          <tr key={idx}>
                            <td className="mono">{t.traceID || t.trace_id}</td>
                            <td className="mono">{t.rootTraceName || '—'}</td>
                            <td className="mono">{t.durationMs ?? '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )
              )}

              {detailTab === 'history' && (
                <div>
                  <Badge value="SCRAPE_AVAILABILITY" />
                  <p className="dim" style={{ marginTop: 8 }}>{selectedDetail.scrape_availability_history?.note}</p>
                  <div>Current Status: <Badge value={selectedDetail.scrape_availability_history?.current_status} /> • Last Seen: {detailSvc.last_seen_at ? fmtTime(detailSvc.last_seen_at) : 'UNKNOWN'}</div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
