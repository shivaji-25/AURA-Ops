import React, { useMemo, useState } from 'react';
import {
  Activity, AlertTriangle, ArrowUpDown, CheckCircle2, Cpu, Database, ExternalLink,
  GitBranch, Globe, HelpCircle, LayoutGrid, RefreshCw, RotateCcw, Server, Table2,
  XCircle, ZoomIn, ZoomOut,
} from 'lucide-react';
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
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
  RECOVERING: '#38bdf8',
  UNKNOWN: '#64748b',
};

const STATUS_RANK = { DOWN: 0, DEGRADED: 1, RECOVERING: 2, UNKNOWN: 3, UP: 4 };

function ServiceIcon({ type }) {
  if (type === 'DATABASE') return <Database size={14} color="#38bdf8" />;
  if (type === 'FRONTEND') return <Globe size={14} color="#a78bfa" />;
  if (type === 'GATEWAY') return <GitBranch size={14} color="#22c55e" />;
  return <Cpu size={14} color="#94a3b8" />;
}

function MeterBar({ label, valuePct, text, color = '#38bdf8' }) {
  const clamped = valuePct != null ? Math.max(0, Math.min(100, Number(valuePct))) : null;
  return (
    <div style={{ marginBottom: 6 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 2 }}>
        <span className="dim">{label}</span>
        <span className="mono">{text}</span>
      </div>
      <div style={{ height: 5, borderRadius: 99, background: 'rgba(148,163,184,0.16)', overflow: 'hidden' }}>
        {clamped != null && (
          <div style={{ height: '100%', width: `${clamped}%`, background: color, borderRadius: 99 }} />
        )}
      </div>
    </div>
  );
}

function PerfChart({ title, data, dataKey = 'value', name = 'Value', unit = '', color = '#38bdf8' }) {
  return (
    <div className="card">
      <div className="card-title"><span>{title}</span><span className="dim mono" style={{ fontSize: 11 }}>{unit}</span></div>
      {!data || data.length === 0 ? (
        <div className="empty" style={{ height: 145, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          Telemetry unavailable or N/A
        </div>
      ) : (
        <div style={{ width: '100%', height: 145 }}>
          <ResponsiveContainer>
            <AreaChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="ts" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 10 }} width={42} />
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

export function ServiceHealthPage({
  services = [],
  healthSummary = null,
  liveHealth = null,
  liveConnection = 'idle',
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
  onSelectIncident,
  onCloseDetail,
  onNavigate,
}) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [critFilter, setCritFilter] = useState('ALL');
  const [viewMode, setViewMode] = useState('table'); // table | cards | graph
  const [sortBy, setSortBy] = useState('service_id');
  const [sortDir, setSortDir] = useState('asc');
  const [zoom, setZoom] = useState(1);
  const [panX, setPanX] = useState(0);
  const [selectedGraphNode, setSelectedGraphNode] = useState(null);
  const [detailTab, setDetailTab] = useState('overview');
  const [logSeverity, setLogSeverity] = useState('ALL');
  const [logSearch, setLogSearch] = useState('');

  const baseItems = healthSummary?.items?.length ? healthSummary.items : services;
  const items = useMemo(() => {
    if (!liveHealth?.items?.length) return baseItems;
    const byName = {};
    baseItems.forEach((s) => { byName[s.name] = s; });
    return liveHealth.items.map((live) => {
      const prev = byName[live.service_name || live.name] || {};
      return {
        ...prev,
        ...live,
        name: live.service_name || live.name,
        freshness: live.telemetry_freshness || prev.freshness,
        explanation: live.health_reason || prev.explanation,
      };
    });
  }, [baseItems, liveHealth]);

  const counts = liveHealth?.counts || healthSummary?.counts || {
    total: items.length,
    healthy: items.filter((s) => s.health_status === 'UP').length,
    degraded: items.filter((s) => s.health_status === 'DEGRADED').length,
    down: items.filter((s) => s.health_status === 'DOWN').length,
    recovering: items.filter((s) => s.health_status === 'RECOVERING').length,
    unknown: items.filter((s) => !s.health_status || s.health_status === 'UNKNOWN').length,
  };
  const impactMap = liveHealth?.impact_map || {};
  const liveLabel = !autoRefresh ? 'PAUSED' : (liveConnection === 'live' ? 'LIVE 3s' : (liveConnection === 'stale' ? 'STALE' : (liveConnection === 'disconnected' ? 'RECONNECTING' : 'CONNECTING')));
  const liveTone = !autoRefresh ? 'UNKNOWN' : (liveConnection === 'live' ? 'UP' : (liveConnection === 'stale' ? 'STALE' : (liveConnection === 'disconnected' ? 'DOWN' : 'UNKNOWN')));

  const toggleSort = (col) => {
    if (sortBy === col) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else {
      setSortBy(col);
      setSortDir(col === 'name' || col === 'health_status' ? 'asc' : 'desc');
    }
  };

  const filtered = useMemo(() => {
    const out = items.filter((s) => {
      if (statusFilter !== 'ALL' && s.health_status !== statusFilter) return false;
      if (typeFilter !== 'ALL' && s.service_type !== typeFilter) return false;
      if (critFilter !== 'ALL' && s.criticality_tier !== critFilter) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        if (!s.name.toLowerCase().includes(q) && !String(s.port || '').includes(q)) return false;
      }
      return true;
    });
    const mult = sortDir === 'asc' ? 1 : -1;
    return [...out].sort((a, b) => {
      if (sortBy === 'name') return a.name.localeCompare(b.name) * mult;
      if (sortBy === 'health_status') return ((STATUS_RANK[a.health_status] ?? 9) - (STATUS_RANK[b.health_status] ?? 9)) * mult;
      const av = a[sortBy] ?? -Infinity;
      const bv = b[sortBy] ?? -Infinity;
      if (av === bv) return 0;
      return (av > bv ? 1 : -1) * mult;
    });
  }, [items, statusFilter, typeFilter, critFilter, search, sortBy, sortDir]);

  const edges = graph?.edges || [];
  const itemByName = useMemo(() => {
    const m = {};
    items.forEach((s) => { m[s.name] = s; });
    return m;
  }, [items]);

  const selectedGraphItem = selectedGraphNode ? itemByName[selectedGraphNode] : null;
  const selectedUpstream = useMemo(
    () => (selectedGraphNode ? [...new Set(edges.filter((e) => e.target === selectedGraphNode).map((e) => e.source))] : []),
    [edges, selectedGraphNode],
  );
  const selectedDownstream = useMemo(
    () => (selectedGraphNode ? [...new Set(edges.filter((e) => e.source === selectedGraphNode).map((e) => e.target))] : []),
    [edges, selectedGraphNode],
  );

  const resetFilters = () => {
    setSearch('');
    setStatusFilter('ALL');
    setTypeFilter('ALL');
    setCritFilter('ALL');
  };

  const rawDetailSvc = selectedDetail?.service;
  const liveDetailMatch = rawDetailSvc && liveHealth?.items
    ? liveHealth.items.find((x) => (x.service_name || x.name) === rawDetailSvc.name)
    : null;
  const detailSvc = rawDetailSvc
    ? { ...rawDetailSvc, ...(selectedDetail?.health_live || {}), ...(liveDetailMatch || {}) }
    : null;
  const detailLogs = (selectedDetail?.logs?.entries || []).filter((l) => {
    if (logSeverity !== 'ALL' && l.severity !== logSeverity) return false;
    if (logSearch.trim()) {
      const q = logSearch.trim().toLowerCase();
      return String(l.message || '').toLowerCase().includes(q) || String(l.trace_id || '').toLowerCase().includes(q);
    }
    return true;
  });
  const detailTransitions = selectedDetail?.health_history || [];
  const grafanaBase = 'http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability';
  const headerGrafanaUrl = selectedGraphNode
    ? `${grafanaBase}?var-service=${encodeURIComponent(selectedGraphNode)}&from=now-${windowMinutes}m&to=now`
    : `${grafanaBase}?from=now-${windowMinutes}m&to=now`;
  const detailDbPoolData = (selectedDetail?.series?.db_pool || []).map((p) => ({
    ...p,
    value: p.utilization_pct != null ? p.utilization_pct : p.active,
  }));
  const detailDbUsesPct = (selectedDetail?.series?.db_pool || []).some((p) => p.utilization_pct != null);

  return (
    <div>
      {/* SECTION A — HEADER */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>Service Health &amp; Topology</span>
              <Badge value="SIMULATION_ONLY" />
              <Badge value={liveTone} label={liveLabel} />
            </div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Env: local-dev • Updated: {lastUpdated ? fmtTime(lastUpdated) : (healthSummary?.checked_at ? fmtTime(healthSummary.checked_at) : '—')}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {onWindowChange && (
              <select className="input" value={windowMinutes} onChange={(e) => onWindowChange(Number(e.target.value))} aria-label="Service time range">
                <option value={5}>Last 5m</option>
                <option value={15}>Last 15m</option>
                <option value={30}>Last 30m</option>
                <option value={60}>Last 1h</option>
                <option value={360}>Last 6h</option>
                <option value={1440}>Last 24h</option>
              </select>
            )}
            {onToggleAutoRefresh && (
              <button className="btn btn-sm" onClick={onToggleAutoRefresh}>Auto: {autoRefresh ? 'Live 3s / Metrics 15s' : 'OFF'}</button>
            )}
            <button className="btn btn-primary btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            <a className="btn btn-sm" href={headerGrafanaUrl} target="_blank" rel="noreferrer">
              Open Grafana <ExternalLink size={12} />
            </a>
          </div>
        </div>
      </div>

      {/* SECTION B — 5 SUMMARY CARDS */}
      <div className="grid grid-4" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        <div className="card"><div className="card-title"><span>Total Services</span><Server size={15} color="#38bdf8" /></div><div className="kpi-val">{counts.total}</div>{counts.recovering > 0 && <div className="kpi-sub">{counts.recovering} RECOVERING</div>}</div>
        <div className="card"><div className="card-title"><span>Healthy (UP)</span><CheckCircle2 size={15} color="#22c55e" /></div><div className="kpi-val" style={{ color: '#22c55e' }}>{counts.healthy}</div></div>
        <div className="card"><div className="card-title"><span>Degraded</span><AlertTriangle size={15} color="#f59e0b" /></div><div className="kpi-val" style={{ color: '#f59e0b' }}>{counts.degraded}</div></div>
        <div className="card"><div className="card-title"><span>Down</span><XCircle size={15} color="#ef4444" /></div><div className="kpi-val" style={{ color: '#ef4444' }}>{counts.down}</div></div>
        <div className="card"><div className="card-title"><span>Unknown</span><HelpCircle size={15} color="#94a3b8" /></div><div className="kpi-val" style={{ color: '#94a3b8' }}>{counts.unknown}</div></div>
      </div>

      {/* SECTION C & D/E — FILTERS & DIRECTORY */}
      <div className="card mt">
        <div className="card-title">
          <span>Monitored CineBook Components ({filtered.length} / {items.length})</span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button className={`btn btn-sm ${viewMode === 'table' ? 'btn-primary' : ''}`} onClick={() => setViewMode('table')}><Table2 size={12} /> Table</button>
            <button className={`btn btn-sm ${viewMode === 'cards' ? 'btn-primary' : ''}`} onClick={() => setViewMode('cards')}><LayoutGrid size={12} /> Cards</button>
            <button className={`btn btn-sm ${viewMode === 'graph' ? 'btn-primary' : ''}`} onClick={() => setViewMode('graph')}><GitBranch size={12} /> Graph</button>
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
            <option value="RECOVERING">RECOVERING</option>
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

        {viewMode === 'table' && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('name')}>Service <ArrowUpDown size={10} /></button></th>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('health_status')}>Status <ArrowUpDown size={10} /></button></th>
                  <th>Type</th><th>Port</th>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('cpu_pct')}>CPU <ArrowUpDown size={10} /></button></th>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('heap_mb')}>Memory <ArrowUpDown size={10} /></button></th>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('req_rate')}>Req/s <ArrowUpDown size={10} /></button></th>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('p95_ms')}>P95 <ArrowUpDown size={10} /></button></th>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('error_ratio_pct')}>Error % <ArrowUpDown size={10} /></button></th>
                  <th><button className="btn btn-sm" onClick={() => toggleSort('active_incidents')}>Incidents <ArrowUpDown size={10} /></button></th>
                  <th>Last Checked</th><th>Details</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((s) => {
                  const lastTs = s.last_checked_at || s.last_success_at || s.last_seen_at;
                  return (
                    <tr key={s.service_id || s.name} title={s.health_reason || s.explanation || undefined}>
                      <td className="mono" style={{ fontWeight: 600 }}>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                          <ServiceIcon type={s.service_type} />
                          {s.name}
                        </span>
                      </td>
                      <td><Badge value={s.health_status} /></td>
                      <td><Badge value={s.service_type} /></td>
                      <td className="mono">{s.port ?? '—'}</td>
                      <td className="mono">{s.cpu_pct != null ? `${s.cpu_pct}%` : 'N/A'}</td>
                      <td className="mono">{s.heap_mb != null ? `${s.heap_mb} MB` : 'N/A'}</td>
                      <td className="mono">{s.req_rate != null ? s.req_rate : 'N/A'}</td>
                      <td className="mono">{s.p95_ms != null ? `${s.p95_ms} ms` : 'N/A'}</td>
                      <td className="mono">{s.error_ratio_pct != null ? `${s.error_ratio_pct}%` : 'N/A'}</td>
                      <td className="mono">{s.active_incidents ?? 0}</td>
                      <td className="dim">{lastTs ? fmtTime(lastTs) : 'UNKNOWN'}</td>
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
                  );
                })}
                {filtered.length === 0 && <tr><td colSpan={12} className="empty">No matching services found.</td></tr>}
              </tbody>
            </table>
          </div>
        )}

        {viewMode === 'cards' && (
          <div className="grid grid-3">
            {filtered.map((s) => {
              const lastTs = s.last_checked_at || s.last_success_at || s.last_seen_at;
              return (
                <div key={s.service_id || s.name} className="card" style={{ background: 'var(--bg-elev)' }}>
                  <div className="card-title">
                    <span className="mono" style={{ fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <ServiceIcon type={s.service_type} />
                      {s.name}
                    </span>
                    <Badge value={s.health_status} />
                  </div>
                  <div className="dim" style={{ fontSize: 11, marginBottom: 8 }}>
                    {s.service_type} • :{s.port} • {s.criticality_tier}{s.is_internal_only ? ' • INTERNAL' : ''}
                  </div>
                  <MeterBar label="CPU" valuePct={s.cpu_pct} text={s.cpu_pct != null ? `${s.cpu_pct}%` : 'N/A'} color="#38bdf8" />
                  <MeterBar
                    label="Memory"
                    valuePct={s.heap_pct}
                    text={s.heap_mb != null ? `${s.heap_mb} MB${s.heap_pct != null ? ` (${s.heap_pct}%)` : ''}` : 'N/A'}
                    color="#a855f7"
                  />
                  <div className="mono dim" style={{ fontSize: 11, display: 'flex', justifyContent: 'space-between', marginTop: 8 }}>
                    <span>Req/s: {s.req_rate != null ? s.req_rate : 'N/A'}</span>
                    <span>P95: {s.p95_ms != null ? `${s.p95_ms} ms` : 'N/A'}</span>
                    <span>Err: {s.error_ratio_pct != null ? `${s.error_ratio_pct}%` : 'N/A'}</span>
                  </div>
                  <div className="dim" style={{ fontSize: 11, display: 'flex', justifyContent: 'space-between', marginTop: 6, marginBottom: 10 }}>
                    <span>Incidents: {s.active_incidents ?? 0}</span>
                    <span>{lastTs ? fmtTime(lastTs) : '—'}</span>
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
              );
            })}
            {filtered.length === 0 && <div className="empty">No matching services found.</div>}
          </div>
        )}
      </div>

      {/* SECTION F — INTERACTIVE DEPENDENCY GRAPH */}
      <div className="card mt" style={viewMode === 'graph' ? { borderColor: '#38bdf8' } : undefined}>
        <div className="card-title">
          <span>Interactive Service Dependency Graph ({items.length} nodes, {edges.length} edges)</span>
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
              const isPotentiallyImpacted = Boolean(impactMap[s.name]) && s.health_status !== 'DOWN';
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
                  {isPotentiallyImpacted && (
                    <rect
                      x={pos.x - 60} y={pos.y - 20} width="120" height="40" rx="10"
                      fill="none" stroke="#f59e0b" strokeWidth="1.5" strokeDasharray="4 3"
                    />
                  )}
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
          <span>● UP (Green)</span><span>● DEGRADED (Amber)</span><span>● DOWN (Red)</span><span>● RECOVERING (Blue)</span><span>● UNKNOWN (Grey)</span>
          <span>⬚ Potential Impact (dashed amber)</span>
          <span>• Cycle handled: catalog-service ↔ booking-service</span>
        </div>

        {selectedGraphItem && (
          <div style={{ marginTop: 12, padding: '10px 12px', borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <strong className="mono">{selectedGraphItem.name}</strong>
                <Badge value={selectedGraphItem.health_status} />
                <span className="dim mono" style={{ fontSize: 11 }}>:{selectedGraphItem.port}</span>
                {impactMap[selectedGraphItem.name] && selectedGraphItem.health_status !== 'DOWN' && (
                  <Badge value="WARNING" label="POTENTIAL_IMPACT" />
                )}
              </div>
              <div className="dim" style={{ fontSize: 11, marginTop: 4 }}>
                Upstream: {selectedUpstream.join(', ') || 'None'} • Downstream: {selectedDownstream.join(', ') || 'None'}
              </div>
            </div>
            <button className="btn btn-sm btn-primary" onClick={() => onSelectService && onSelectService(selectedGraphItem.service_id)}>
              View Full Details
            </button>
          </div>
        )}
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
            <div className="dim">Loading telemetry, incidents, logs, traces, and health history...</div>
          ) : (
            <>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 12 }}>
                {['overview', 'performance', 'dependencies', 'incidents', 'anomalies', 'logs', 'traces', 'history'].map((t) => (
                  <button
                    key={t}
                    className={`btn btn-sm ${detailTab === t ? 'btn-primary' : ''}`}
                    onClick={() => setDetailTab(t)}
                  >
                    {t === 'history' ? 'HEALTH HISTORY' : t.toUpperCase()}
                  </button>
                ))}
              </div>

              {detailTab === 'overview' && (
                <div className="grid grid-3">
                  <div><strong>Status:</strong> <Badge value={detailSvc.health_status} /></div>
                  <div><strong>Freshness:</strong> <Badge value={detailSvc.telemetry_freshness || 'MISSING'} /></div>
                  <div><strong>Health Source:</strong> <span className="mono">{detailSvc.health_source || 'none'}</span></div>
                  <div><strong>Type / Port:</strong> <span className="mono">{detailSvc.service_type} :{detailSvc.port}</span></div>
                  <div><strong>Criticality:</strong> <Badge value={detailSvc.criticality_tier} /></div>
                  <div><strong>Gateway Route:</strong> <span className="mono">{detailSvc.gateway_route || 'internal-only'}</span></div>
                  <div><strong>Last Checked:</strong> <span>{detailSvc.last_checked_at ? fmtTime(detailSvc.last_checked_at) : '—'}</span></div>
                  <div><strong>Last Healthy:</strong> <span>{detailSvc.last_success_at || detailSvc.last_seen_at ? fmtTime(detailSvc.last_success_at || detailSvc.last_seen_at) : 'UNKNOWN'}</span></div>
                  <div><strong>Last Failure:</strong> <span>{detailSvc.last_failure_at ? fmtTime(detailSvc.last_failure_at) : '—'}</span></div>
                  <div><strong>Consecutive Failures:</strong> <span className="mono">{detailSvc.consecutive_failures ?? 0}</span></div>
                  <div><strong>Consecutive Successes:</strong> <span className="mono">{detailSvc.consecutive_successes ?? 0}</span></div>
                  <div><strong>Prometheus Exporter:</strong> <span>{detailSvc.telemetry_sources?.prometheus || 'None (direct probe only)'}</span></div>
                  {detailSvc.health_reason && (
                    <div style={{ gridColumn: '1 / -1' }}><strong>Reason:</strong> <span className="dim">{detailSvc.health_reason}</span></div>
                  )}
                </div>
              )}

              {detailTab === 'performance' && (
                <div className="grid grid-2">
                  <PerfChart title="CPU Utilization" data={selectedDetail.series?.cpu_pct} name="CPU %" unit="%" color="#38bdf8" />
                  <PerfChart title="JVM Heap Used" data={selectedDetail.series?.jvm_heap_mb} name="Heap MB" unit="MB" color="#a855f7" />
                  <PerfChart title="Request Throughput" data={selectedDetail.series?.http_request_rate} name="req/s" unit="req/s" color="#22c55e" />
                  <PerfChart title="P95 Latency" data={selectedDetail.series?.http_latency_p95_ms} name="P95 ms" unit="ms" color="#f59e0b" />
                  <PerfChart title="HTTP Error Ratio" data={selectedDetail.series?.http_error_ratio_pct} name="Error %" unit="%" color="#ef4444" />
                  <PerfChart title="DB Pool Utilization" data={detailDbPoolData} name={detailDbUsesPct ? 'Utilization %' : 'Active Conns'} unit={detailDbUsesPct ? '%' : 'conns'} color="#14b8a6" />
                  <PerfChart title="Active JVM Threads" data={selectedDetail.series?.jvm_threads_live} name="Threads" unit="threads" color="#eab308" />
                </div>
              )}

              {detailTab === 'dependencies' && (
                <div>
                  {selectedDetail.dependency_health?.potential_impact && (
                    <div className="banner-info" style={{ marginBottom: 12 }}>
                      Potential impact detected: downstream dependency{' '}
                      {(selectedDetail.dependency_health.potential_impact.affected_dependencies || []).map((d) => d.service).join(', ')}{' '}
                      is currently confirmed DOWN.
                    </div>
                  )}
                  <div className="grid grid-2">
                    <div>
                      <strong>Upstream Callers:</strong>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
                        {(selectedDetail.dependency_health?.upstream || (detailSvc.upstream_services || []).map((n) => ({ name: n, health_status: itemByName[n]?.health_status || 'UNKNOWN' }))).map((u) => (
                          <div key={u.name} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', borderRadius: 6, background: 'var(--bg-elev)' }}>
                            <span className="mono">{u.name}</span>
                            <Badge value={u.health_status} />
                          </div>
                        ))}
                        {(detailSvc.upstream_services || []).length === 0 && <div className="dim">None</div>}
                      </div>
                    </div>
                    <div>
                      <strong>Downstream Dependencies:</strong>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
                        {(selectedDetail.dependency_health?.downstream || (detailSvc.downstream_services || []).map((n) => ({ name: n, health_status: itemByName[n]?.health_status || 'UNKNOWN' }))).map((d) => (
                          <div key={d.name} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 10px', borderRadius: 6, background: 'var(--bg-elev)' }}>
                            <span className="mono">{d.name}</span>
                            <Badge value={d.health_status} />
                          </div>
                        ))}
                        {(detailSvc.downstream_services || []).length === 0 && <div className="dim">None</div>}
                      </div>
                    </div>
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
                          <td>
                            <button
                              className="btn btn-sm"
                              onClick={() => (onSelectIncident ? onSelectIncident(i.incident_id) : onNavigate && onNavigate('incidents'))}
                            >
                              Open Incident
                            </button>
                          </td>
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
                  <div style={{ display: 'flex', gap: 8, marginBottom: 8, flexWrap: 'wrap' }}>
                    <select className="input" value={logSeverity} onChange={(e) => setLogSeverity(e.target.value)} aria-label="Log severity">
                      <option value="ALL">All Severities</option>
                      <option value="ERROR">ERROR</option>
                      <option value="WARN">WARN</option>
                      <option value="INFO">INFO</option>
                    </select>
                    <input
                      className="input"
                      placeholder="Search message or trace_id..."
                      value={logSearch}
                      onChange={(e) => setLogSearch(e.target.value)}
                    />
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
                      <thead><tr><th>Trace ID</th><th>Root Service</th><th>Root Operation</th><th>Duration (ms)</th><th>Note</th></tr></thead>
                      <tbody>
                        {selectedDetail.traces.items.map((t, idx) => {
                          const dur = Number(t.durationMs ?? 0);
                          return (
                            <tr key={idx}>
                              <td className="mono">{t.traceID || t.trace_id}</td>
                              <td className="mono">{t.rootServiceName || detailSvc.name}</td>
                              <td className="mono">{t.rootTraceName || '—'}</td>
                              <td className="mono">{t.durationMs ?? '—'}</td>
                              <td>{dur >= 500 ? <Badge value="DEGRADED" label="SLOW" /> : <Badge value="UP" label="OK" />}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )
              )}

              {detailTab === 'history' && (
                <div>
                  <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', marginBottom: 10 }}>
                    <Badge value="SCRAPE_AVAILABILITY" />
                    <span>Current: <Badge value={selectedDetail.scrape_availability_history?.current_status || detailSvc.health_status} /></span>
                    <span className="dim">Last Seen: {detailSvc.last_seen_at ? fmtTime(detailSvc.last_seen_at) : 'UNKNOWN'}</span>
                  </div>
                  <p className="dim" style={{ fontSize: 12, marginTop: 0 }}>{selectedDetail.scrape_availability_history?.note}</p>
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Observed At</th><th>Transition</th><th>Source</th><th>Downtime</th><th>Reason</th><th>Incident</th></tr></thead>
                      <tbody>
                        {detailTransitions.map((h) => (
                          <tr key={h.audit_id}>
                            <td className="dim">{fmtTime(h.observed_at)}</td>
                            <td>
                              <Badge value={h.previous_status || 'UNKNOWN'} /> → <Badge value={h.new_status || 'UNKNOWN'} />
                            </td>
                            <td className="mono">{h.health_source || '—'}</td>
                            <td className="mono">{h.downtime_seconds != null ? `${h.downtime_seconds}s` : '—'}</td>
                            <td style={{ fontSize: 12 }}>{h.health_reason || '—'}</td>
                            <td>
                              {h.incident_id != null && onSelectIncident ? (
                                <button className="btn btn-sm" onClick={() => onSelectIncident(h.incident_id)}>#{h.incident_id}</button>
                              ) : (h.incident_id != null ? `#${h.incident_id}` : '—')}
                            </td>
                          </tr>
                        ))}
                        {detailTransitions.length === 0 && (
                          <tr><td colSpan={6} className="empty">No persisted status transitions recorded yet.</td></tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
