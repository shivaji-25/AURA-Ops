import React, { useMemo, useState } from 'react';
import {
  AlertTriangle, ArrowUpDown, CheckCircle2, Cpu, Database, ExternalLink,
  FileSearch, GitBranch, Globe, HelpCircle, RefreshCw, Server, XCircle,
} from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

const STATUS_RANK = { DOWN: 0, DEGRADED: 1, RECOVERING: 2, UNKNOWN: 3, UP: 4 };

function ServiceIcon({ type }) {
  if (type === 'DATABASE') return <Database size={14} color="#38bdf8" />;
  if (type === 'FRONTEND') return <Globe size={14} color="#a78bfa" />;
  if (type === 'GATEWAY') return <GitBranch size={14} color="#22c55e" />;
  return <Cpu size={14} color="#94a3b8" />;
}

function SmallPerfChart({ title, data, name = 'Value', unit = '', color = '#38bdf8' }) {
  return (
    <div style={{ padding: 10, borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, fontWeight: 600, marginBottom: 4 }}>
        <span>{title}</span>
        <span className="dim mono">{unit}</span>
      </div>
      {!data || data.length === 0 ? (
        <div className="dim" style={{ height: 110, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11 }}>
          Telemetry unavailable (N/A)
        </div>
      ) : (
        <div style={{ width: '100%', height: 110 }}>
          <ResponsiveContainer>
            <AreaChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="ts" tick={{ fontSize: 9 }} />
              <YAxis tick={{ fontSize: 9 }} width={36} />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
              <Area type="monotone" dataKey="value" name={name} stroke={color} fill={color} fillOpacity={0.18} connectNulls={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function formatDowntime(isoStart) {
  if (!isoStart) return 'N/A';
  const startMs = Date.parse(isoStart);
  if (Number.isNaN(startMs)) return 'N/A';
  const sec = Math.max(0, Math.floor((Date.now() - startMs) / 1000));
  if (sec < 60) return `${sec}s`;
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min}m ${sec % 60}s`;
  return `${Math.floor(min / 60)}h ${min % 60}m`;
}

export function ServiceHealthPage({
  services = [],
  healthSummary = null,
  liveHealth = null,
  liveConnection = 'idle',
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
  const [staleOnly, setStaleOnly] = useState(false);
  const [sortBy, setSortBy] = useState('name');
  const [sortDir, setSortDir] = useState('asc');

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

  // Ensure Total = Healthy + Down + Degraded + Unknown (RECOVERING grouped under Unknown until ready)
  const counts = useMemo(() => {
    const healthy = items.filter((s) => s.health_status === 'UP').length;
    const down = items.filter((s) => s.health_status === 'DOWN').length;
    const degraded = items.filter((s) => s.health_status === 'DEGRADED').length;
    const recovering = items.filter((s) => s.health_status === 'RECOVERING').length;
    const unknown = items.length - healthy - down - degraded;
    return { total: items.length, healthy, down, degraded, recovering, unknown };
  }, [items]);

  const backendDisconnected = liveConnection === 'disconnected';
  const liveLabel = !autoRefresh
    ? 'PAUSED'
    : liveConnection === 'live'
      ? 'LIVE'
      : liveConnection === 'stale'
        ? 'STALE'
        : backendDisconnected
          ? 'DISCONNECTED'
          : 'CONNECTING';
  const liveTone = !autoRefresh
    ? 'UNKNOWN'
    : liveConnection === 'live'
      ? 'UP'
      : liveConnection === 'stale'
        ? 'STALE'
        : backendDisconnected
          ? 'DOWN'
          : 'UNKNOWN';

  const toggleSort = (col) => {
    if (sortBy === col) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else {
      setSortBy(col);
      setSortDir(col === 'name' || col === 'health_status' ? 'asc' : 'desc');
    }
  };

  const filtered = useMemo(() => {
    const out = items.filter((s) => {
      if (statusFilter !== 'ALL') {
        if (statusFilter === 'UNKNOWN') {
          if (['UP', 'DOWN', 'DEGRADED'].includes(s.health_status)) return false;
        } else if (s.health_status !== statusFilter) {
          return false;
        }
      }
      if (staleOnly && (s.telemetry_freshness || s.freshness) !== 'STALE') return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        if (!s.name.toLowerCase().includes(q) && !String(s.port || '').includes(q) && !String(s.service_type || '').toLowerCase().includes(q)) {
          return false;
        }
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
  }, [items, statusFilter, staleOnly, search, sortBy, sortDir]);

  const transitions = (liveHealth?.recent_transitions || []).slice(0, 10);

  const rawDetailSvc = selectedDetail?.service;
  const liveDetailMatch = rawDetailSvc && liveHealth?.items
    ? liveHealth.items.find((x) => (x.service_name || x.name) === rawDetailSvc.name)
    : null;
  const detailSvc = rawDetailSvc
    ? { ...rawDetailSvc, ...(selectedDetail?.health_live || {}), ...(liveDetailMatch || {}) }
    : null;
  const activeInc = (selectedDetail?.incidents || []).find((i) => !['RESOLVED', 'CLOSED'].includes(String(i.status || '').toUpperCase()));
  const grafanaBase = 'http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability';
  const detailGrafanaUrl = selectedDetail?.grafana_url || (
    detailSvc ? `${grafanaBase}?var-service=${encodeURIComponent(detailSvc.name)}&from=now-${windowMinutes}m&to=now` : grafanaBase
  );

  return (
    <div>
      {backendDisconnected && (
        <div className="banner-err" role="alert">
          Backend disconnected — unable to fetch live service health. Displayed observations may be stale.
        </div>
      )}

      {/* SECTION 1 — HEADER, SEARCH, FILTERS & REFRESH */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>Service Health</span>
              <Badge value={liveTone} label={liveLabel} />
            </div>
            <div className="dim" style={{ fontSize: 12, marginTop: 2 }}>
              Last updated: {lastUpdated ? fmtTime(lastUpdated) : (healthSummary?.checked_at ? fmtTime(healthSummary.checked_at) : '—')}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <input
              className="input"
              placeholder="Search services..."
              aria-label="Search services"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select className="input" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Health status filter">
              <option value="ALL">All Services</option>
              <option value="UP">Healthy</option>
              <option value="DOWN">Down</option>
              <option value="DEGRADED">Degraded</option>
              <option value="UNKNOWN">Unknown</option>
            </select>
            <label className="row dim" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input type="checkbox" checked={staleOnly} onChange={(e) => setStaleOnly(e.target.checked)} />
              Stale only
            </label>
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

      {/* SECTION 2 — EXACTLY FIVE CLICKABLE SUMMARY CARDS */}
      <div className="grid" data-testid="service-health-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: statusFilter === 'ALL' ? '#38bdf8' : undefined }} onClick={() => setStatusFilter('ALL')}>
          <div className="card-title"><span>Total Services</span><Server size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{counts.total}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: statusFilter === 'UP' ? '#22c55e' : undefined }} onClick={() => setStatusFilter('UP')}>
          <div className="card-title"><span>Healthy Services</span><CheckCircle2 size={15} color="#22c55e" /></div>
          <div className="kpi-val" style={{ color: '#22c55e' }}>{counts.healthy}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: statusFilter === 'DOWN' ? '#ef4444' : undefined }} onClick={() => setStatusFilter('DOWN')}>
          <div className="card-title"><span>Down Services</span><XCircle size={15} color="#ef4444" /></div>
          <div className="kpi-val" style={{ color: counts.down > 0 ? '#ef4444' : 'var(--text)' }}>{counts.down}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: statusFilter === 'DEGRADED' ? '#f59e0b' : undefined }} onClick={() => setStatusFilter('DEGRADED')}>
          <div className="card-title"><span>Degraded Services</span><AlertTriangle size={15} color="#f59e0b" /></div>
          <div className="kpi-val" style={{ color: counts.degraded > 0 ? '#f59e0b' : 'var(--text)' }}>{counts.degraded}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: statusFilter === 'UNKNOWN' ? '#94a3b8' : undefined }} onClick={() => setStatusFilter('UNKNOWN')}>
          <div className="card-title"><span>Unknown Services</span><HelpCircle size={15} color="#94a3b8" /></div>
          <div className="kpi-val" style={{ color: '#94a3b8' }}>{counts.unknown}</div>
          {counts.recovering > 0 && <div className="kpi-sub">{counts.recovering} recovering</div>}
        </button>
      </div>

      {/* SECTION 3 — LIVE SERVICE HEALTH TABLE */}
      <div className="card mt">
        <div className="card-title">
          <span>Services ({filtered.length} / {counts.total})</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('name')}>Service <ArrowUpDown size={10} /></button></th>
                <th>Type</th>
                <th>Port</th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('health_status')}>Health <ArrowUpDown size={10} /></button></th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('cpu_pct')}>CPU <ArrowUpDown size={10} /></button></th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('heap_mb')}>Memory <ArrowUpDown size={10} /></button></th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('p95_ms')}>Response <ArrowUpDown size={10} /></button></th>
                <th>Last Checked</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => {
                const lastTs = s.last_checked_at || s.last_success_at || s.last_seen_at;
                const freshness = s.telemetry_freshness || s.freshness;
                return (
                  <tr key={s.service_id || s.name} title={s.health_reason || s.explanation || undefined}>
                    <td className="mono" style={{ fontWeight: 600 }}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <ServiceIcon type={s.service_type} />
                        {s.name}
                      </span>
                    </td>
                    <td><Badge value={s.service_type} /></td>
                    <td className="mono">
                      {s.port ?? '—'}
                      {s.is_internal_only && <span className="dim" style={{ fontSize: 10, marginLeft: 4 }}>internal</span>}
                    </td>
                    <td>
                      <Badge value={s.health_status || 'UNKNOWN'} />
                      {freshness === 'STALE' && <span className="dim" style={{ fontSize: 10, marginLeft: 4 }}>STALE</span>}
                    </td>
                    <td className="mono">{s.cpu_pct != null ? `${s.cpu_pct}%` : 'N/A'}</td>
                    <td className="mono">{s.heap_mb != null ? `${s.heap_mb} MB` : 'N/A'}</td>
                    <td className="mono">{s.p95_ms != null ? `${s.p95_ms} ms` : 'N/A'}</td>
                    <td className="dim" style={{ fontSize: 11 }}>{lastTs ? fmtTime(lastTs) : '—'}</td>
                    <td style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      {s.health_status === 'DOWN' && s.active_incident_id != null && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ background: '#16a34a', borderColor: '#16a34a', color: '#fff' }}
                          onClick={() => (onSelectIncident ? onSelectIncident(s.active_incident_id) : onNavigate && onNavigate('incidents'))}
                        >
                          Resolve #{s.active_incident_id}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-sm btn-primary"
                        onClick={() => onSelectService && onSelectService(s.service_id)}
                      >
                        View Details
                      </button>
                    </td>
                  </tr>
                );
              })}
              {filtered.length === 0 && (
                <tr><td colSpan={9} className="empty">No services match the current filter.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION 4 — ON-DEMAND INDIVIDUAL SERVICE DETAILS DRAWER */}
      {(detailLoading || detailSvc) && (
        <aside
          className="card mt"
          aria-label="Service details drawer"
          style={{ borderColor: '#38bdf8' }}
        >
          <div className="card-title">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              {detailSvc ? `${detailSvc.name} — Service Details` : 'Loading Service Details...'}
              {detailSvc && <Badge value={detailSvc.health_status || 'UNKNOWN'} />}
            </span>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {onWindowChange && (
                <select className="input" value={windowMinutes} onChange={(e) => onWindowChange(Number(e.target.value))} aria-label="Details time range">
                  <option value={15}>Last 15m</option>
                  <option value={60}>Last 1h</option>
                  <option value={360}>Last 6h</option>
                  <option value={1440}>Last 24h</option>
                </select>
              )}
              {activeInc && (
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ background: '#16a34a', borderColor: '#16a34a', color: '#fff' }}
                  onClick={() => (onSelectIncident ? onSelectIncident(activeInc.incident_id) : onNavigate && onNavigate('incidents'))}
                >
                  Resolve Incident #{activeInc.incident_id}
                </button>
              )}
              {onNavigate && (
                <button type="button" className="btn btn-sm" onClick={() => onNavigate('evidence')}>
                  <FileSearch size={12} /> View Evidence
                </button>
              )}
              {detailSvc && (
                <a className="btn btn-sm" href={detailGrafanaUrl} target="_blank" rel="noreferrer">
                  Open Grafana <ExternalLink size={12} />
                </a>
              )}
              {onCloseDetail && <button type="button" className="btn btn-sm" onClick={onCloseDetail}>Close</button>}
            </div>
          </div>

          {detailLoading ? (
            <div className="dim">Loading service details and performance graphs...</div>
          ) : (
            <>
              <div className="grid grid-3" style={{ gap: 10, fontSize: 12.5, marginBottom: 12 }}>
                <div><span className="dim">Service ID:</span> <strong className="mono">{detailSvc.service_id}</strong></div>
                <div><span className="dim">Type / Port:</span> <strong className="mono">{detailSvc.service_type} :{detailSvc.port}</strong></div>
                <div><span className="dim">Monitoring Source:</span> <span className="mono">{detailSvc.health_source || 'none'}</span></div>
                <div><span className="dim">Last Checked:</span> <span className="mono">{detailSvc.last_checked_at ? fmtTime(detailSvc.last_checked_at) : '—'}</span></div>
                <div><span className="dim">Last Healthy:</span> <span className="mono">{detailSvc.last_success_at || detailSvc.last_seen_at ? fmtTime(detailSvc.last_success_at || detailSvc.last_seen_at) : 'UNKNOWN'}</span></div>
                <div><span className="dim">Last Failure:</span> <span className="mono">{detailSvc.last_failure_at ? fmtTime(detailSvc.last_failure_at) : '—'}</span></div>
                <div><span className="dim">Current Downtime:</span> <strong className="mono">{detailSvc.health_status === 'DOWN' ? formatDowntime(detailSvc.last_failure_at) : '0s'}</strong></div>
                <div><span className="dim">Freshness:</span> <Badge value={detailSvc.telemetry_freshness || 'UNKNOWN'} /></div>
                <div><span className="dim">Active Incident:</span> {activeInc ? <strong className="mono">#{activeInc.incident_id} ({activeInc.severity})</strong> : <span className="dim">None</span>}</div>
                {detailSvc.health_reason && (
                  <div style={{ gridColumn: '1 / -1' }}><span className="dim">Last Observed Reason:</span> {detailSvc.health_reason}</div>
                )}
                {(detailSvc.downstream_services || []).length > 0 && (
                  <div style={{ gridColumn: '1 / -1' }}>
                    <span className="dim">Direct Dependencies:</span>{' '}
                    <span className="mono">{detailSvc.downstream_services.join(', ')}</span>
                  </div>
                )}
              </div>

              <div className="grid grid-2" style={{ gap: 10 }}>
                <SmallPerfChart title="CPU Utilization (Process)" data={selectedDetail.series?.cpu_pct} name="CPU %" unit="%" color="#38bdf8" />
                <SmallPerfChart title="Memory Usage (JVM Heap)" data={selectedDetail.series?.jvm_heap_mb} name="Heap MB" unit="MB" color="#a855f7" />
                <SmallPerfChart title="HTTP Response Time (P95)" data={selectedDetail.series?.http_latency_p95_ms} name="P95 ms" unit="ms" color="#f59e0b" />
                <SmallPerfChart title="HTTP Error Rate" data={selectedDetail.series?.http_error_ratio_pct} name="Error %" unit="%" color="#ef4444" />
              </div>
            </>
          )}
        </aside>
      )}

      {/* SECTION 5 — RECENT HEALTH CHANGES (Latest 5–10 verified transitions) */}
      <div className="card mt">
        <div className="card-title">
          <span>Recent Health Changes ({transitions.length})</span>
        </div>
        {transitions.length === 0 ? (
          <div className="dim" style={{ padding: '12px 4px', fontSize: 12 }}>
            No service health transitions recorded yet.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Timestamp</th><th>Service</th><th>Previous</th><th>Current</th><th>Reason</th></tr>
              </thead>
              <tbody>
                {transitions.map((t, idx) => (
                  <tr key={`${t.service_name}-${t.timestamp || idx}`}>
                    <td className="dim" style={{ fontSize: 11 }}>{fmtTime(t.timestamp || t.changed_at)}</td>
                    <td className="mono" style={{ fontWeight: 600 }}>{t.service_name}</td>
                    <td><Badge value={t.previous_status || t.from_status || 'UNKNOWN'} /></td>
                    <td><Badge value={t.new_status || t.to_status || 'UNKNOWN'} /></td>
                    <td style={{ fontSize: 12 }}>{t.reason || t.health_reason || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
