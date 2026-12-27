import React, { useState } from 'react';
import {
  Activity, AlertTriangle, ArrowUpDown, CheckCircle2, FileSearch, GitBranch,
  RefreshCw, RotateCcw, Search, ShieldAlert, XCircle,
} from 'lucide-react';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

const SEV_COLOR = { CRITICAL: '#ef4444', HIGH: '#f97316', MEDIUM: '#f59e0b', LOW: '#38bdf8' };

function fmtDuration(sec) {
  if (sec == null) return 'N/A';
  if (sec < 60) return `${Math.round(sec)}s`;
  if (sec < 3600) return `${Math.floor(sec / 60)}m ${Math.round(sec % 60)}s`;
  return `${Math.floor(sec / 3600)}h ${Math.floor((sec % 3600) / 60)}m`;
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
  selectedIncidentId = null,
  userRole = 'VIEWER',
  autoRefresh = true,
  backendUnavailable = false,
  lastUpdated = null,
  onToggleAutoRefresh,
  onRefresh,
  onSelectIncident,
  onCloseDetail,
  onTransitionStatus,
  onNavigateModule,
}) {
  const [rationale, setRationale] = useState('');
  const [busyTransition, setBusyTransition] = useState(false);

  const canOperate = ['OPERATOR', 'ADMIN'].includes(String(userRole).toUpperCase());
  const limit = filters.limit || 25;
  const offset = filters.offset || 0;
  const pageNo = Math.floor(offset / limit) + 1;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  const sevChart = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((k) => ({
    name: k,
    value: summary?.by_severity?.[k] || 0,
  }));

  const toggleSort = (col) => {
    if (filters.sort_by === col) {
      onFiltersChange({ ...filters, sort_dir: filters.sort_dir === 'asc' ? 'desc' : 'asc', offset: 0 });
    } else {
      onFiltersChange({ ...filters, sort_by: col, sort_dir: col === 'started_at' ? 'desc' : 'asc', offset: 0 });
    }
  };

  const resetFilters = () => onFiltersChange({
    status: 'ALL', severity: 'ALL', primary_service_id: '', source: 'ALL', q: '', range: 'ALL',
    custom_start: '', custom_end: '', operational_only: true, sort_by: 'started_at', sort_dir: 'desc', limit: 25, offset: 0,
  });

  const handleTransition = async (incId, targetStatus) => {
    if (!onTransitionStatus) return;
    setBusyTransition(true);
    try {
      const note = rationale.trim() || `Transitioned to ${targetStatus} via Incident Monitoring`;
      await onTransitionStatus(incId, targetStatus, note, detailInc?.status);
      setRationale('');
    } finally {
      setBusyTransition(false);
    }
  };

  const detailInc = selectedDetail?.incident;
  const timeline = selectedDetail?.timeline || [];
  const rawAllowed = detailInc?.allowed_transitions || [];
  const allowedTransitions = detailInc?.status === 'OPEN' && !rawAllowed.includes('RESOLVED')
    ? [...rawAllowed, 'RESOLVED']
    : rawAllowed;

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          Backend connection lost — unable to load live incident updates. Showing last received data.
        </div>
      )}

      {/* SECTION 1 — HEADER, SEARCH, DATE RANGE & REFRESH */}
      <div className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 16, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span>Incident Monitoring</span>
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
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
              <Search size={13} style={{ position: 'absolute', left: 8, color: 'var(--text-dim)' }} />
              <input
                className="input"
                style={{ paddingLeft: 26 }}
                placeholder="Search incidents..."
                aria-label="Search incidents"
                value={filters.q || ''}
                onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
              />
            </div>
            <select
              className="input"
              aria-label="Incident date range"
              value={filters.range || 'ALL'}
              onChange={(e) => onFiltersChange({ ...filters, range: e.target.value, offset: 0 })}
            >
              <option value="ALL">All Time</option>
              <option value="15m">Last 15m</option>
              <option value="1h">Last 1h</option>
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
      <div className="grid" data-testid="incident-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: (filters.status || 'ALL') === 'ALL' && (filters.severity || 'ALL') === 'ALL' ? '#38bdf8' : undefined }} onClick={() => onFiltersChange({ ...filters, status: 'ALL', severity: 'ALL', offset: 0 })}>
          <div className="card-title"><span>Total Incidents</span><AlertTriangle size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{summary?.total ?? total}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: filters.status === 'OPEN' ? '#f59e0b' : undefined }} onClick={() => onFiltersChange({ ...filters, status: 'OPEN', offset: 0 })}>
          <div className="card-title"><span>Open Incidents</span><ShieldAlert size={15} color="#f59e0b" /></div>
          <div className="kpi-val" style={{ color: '#f59e0b' }}>{summary?.open ?? '—'}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: filters.severity === 'CRITICAL' ? '#ef4444' : undefined }} onClick={() => onFiltersChange({ ...filters, severity: 'CRITICAL', offset: 0 })}>
          <div className="card-title"><span>Critical Incidents</span><XCircle size={15} color="#ef4444" /></div>
          <div className="kpi-val" style={{ color: '#ef4444' }}>{summary?.critical ?? '—'}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: filters.status === 'INVESTIGATING' ? '#a78bfa' : undefined }} onClick={() => onFiltersChange({ ...filters, status: 'INVESTIGATING', offset: 0 })}>
          <div className="card-title"><span>Investigating Incidents</span><Activity size={15} color="#a78bfa" /></div>
          <div className="kpi-val" style={{ color: '#a78bfa' }}>{summary?.investigating ?? '—'}</div>
        </button>
        <button type="button" className="card" style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', borderColor: filters.status === 'RESOLVED' ? '#22c55e' : undefined }} onClick={() => onFiltersChange({ ...filters, status: 'RESOLVED', offset: 0 })}>
          <div className="card-title"><span>Resolved Incidents</span><CheckCircle2 size={15} color="#22c55e" /></div>
          <div className="kpi-val" style={{ color: '#22c55e' }}>{summary?.resolved ?? '—'}</div>
        </button>
      </div>

      {/* SECTION 3 — EXACTLY TWO ESSENTIAL CHARTS */}
      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title"><span>Incident Trend</span></div>
          {!summary?.trend?.length ? (
            <div className="empty" style={{ height: 170, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>No trend data in selected range</div>
          ) : (
            <div style={{ width: '100%', height: 170 }}>
              <ResponsiveContainer>
                <AreaChart data={summary.trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="bucket" tick={{ fontSize: 10 }} tickFormatter={(v) => String(v).slice(11)} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={34} />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                  <Area type="monotone" dataKey="total" name="Created" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.18} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-title"><span>Severity Distribution</span></div>
          <div style={{ width: '100%', height: 170 }}>
            <ResponsiveContainer>
              <BarChart data={sevChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={34} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                <Bar dataKey="value" name="Incidents" radius={[4, 4, 0, 0]}>
                  {sevChart.map((d) => (
                    <Cell key={d.name} fill={SEV_COLOR[d.name] || '#38bdf8'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* SECTION 4 — FULL-WIDTH LIVE INCIDENT TABLE */}
      <div className="card mt">
        <div className="card-title">
          <span>Incidents ({total} matching)</span>
          <span className="dim mono" style={{ fontSize: 11 }}>Page {pageNo} / {totalPages}</span>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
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
            <option value="OPEN">OPEN</option>
            <option value="INVESTIGATING">INVESTIGATING</option>
            <option value="AWAITING_APPROVAL">AWAITING_APPROVAL</option>
            <option value="RESOLVED">RESOLVED</option>
            <option value="CLOSED">CLOSED</option>
          </select>
          <label
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer' }}
            title="Include MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents"
          >
            <input
              type="checkbox"
              checked={filters.operational_only === false}
              onChange={(e) => onFiltersChange({ ...filters, operational_only: !e.target.checked, offset: 0 })}
            />
            Include test data
          </label>
          <button type="button" className="btn btn-sm" onClick={resetFilters}>
            <RotateCcw size={12} /> Clear Filters
          </button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('incident_id')}>ID <ArrowUpDown size={10} /></button></th>
                <th>Affected Service</th>
                <th>Problem Title</th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('severity')}>Severity <ArrowUpDown size={10} /></button></th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('status')}>Status <ArrowUpDown size={10} /></button></th>
                <th><button type="button" className="btn btn-sm" onClick={() => toggleSort('started_at')}>Detected <ArrowUpDown size={10} /></button></th>
                <th>Duration</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((inc) => (
                <tr
                  key={inc.incident_id}
                  style={Number(selectedIncidentId) === Number(inc.incident_id) ? { background: 'rgba(56,189,248,0.1)' } : undefined}
                >
                  <td className="mono">#{inc.incident_id}</td>
                  <td className="mono">{inc.service_name || (inc.primary_service_id ? `#${inc.primary_service_id}` : '—')}</td>
                  <td style={{ maxWidth: 320 }}>{inc.title || '—'}</td>
                  <td><Badge value={inc.severity} /></td>
                  <td><Badge value={inc.status} /></td>
                  <td className="dim" style={{ fontSize: 11 }}>{fmtTime(inc.started_at)}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{fmtDuration(inc.duration_seconds)}</td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      onClick={() => onSelectIncident && onSelectIncident(inc.incident_id)}
                    >
                      View Details
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={8} className="empty">No incidents match the current filters.</td></tr>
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

      {/* SECTION 5 — ON-DEMAND INDIVIDUAL INCIDENT DETAILS DRAWER */}
      {(detailLoading || detailInc) && (
        <aside className="card mt" aria-label="Incident details drawer" style={{ borderColor: '#38bdf8' }}>
          <div className="card-title">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              {detailInc ? `Incident #${detailInc.incident_id} — ${detailInc.title}` : 'Loading Incident Details...'}
              {detailInc && <Badge value={detailInc.severity} />}
              {detailInc && <Badge value={detailInc.status} />}
            </span>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {detailInc && onNavigateModule && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigateModule('rca', detailInc.incident_id)}>
                    <GitBranch size={12} /> View Root Cause
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigateModule('evidence', detailInc.incident_id)}>
                    <FileSearch size={12} /> View Evidence
                  </button>
                </>
              )}
              {onCloseDetail && <button type="button" className="btn btn-sm" onClick={onCloseDetail}>Close</button>}
            </div>
          </div>

          {detailLoading ? (
            <div className="dim">Loading incident details and activity timeline...</div>
          ) : (
            <div style={{ fontSize: 12.5 }}>
              <div className="grid grid-3" style={{ gap: 10, marginBottom: 12 }}>
                <div><span className="dim">Incident ID:</span> <strong className="mono">{detailInc.incident_key || `#${detailInc.incident_id}`}</strong></div>
                <div><span className="dim">Affected Service:</span> <strong className="mono">{detailInc.service_name || '—'}</strong></div>
                <div><span className="dim">Detection Source:</span> <Badge value={detailInc.source} /></div>
                <div><span className="dim">First Detected:</span> <span className="mono">{fmtTime(detailInc.started_at)}</span></div>
                <div><span className="dim">Last Observed:</span> <span className="mono">{detailInc.updated_at ? fmtTime(detailInc.updated_at) : fmtTime(detailInc.started_at)}</span></div>
                <div><span className="dim">Resolved At:</span> <span className="mono">{detailInc.resolved_at ? fmtTime(detailInc.resolved_at) : '—'}</span></div>
                <div><span className="dim">Duration:</span> <strong className="mono">{fmtDuration(detailInc.duration_seconds)}</strong></div>
                <div><span className="dim">Category:</span> <span className="mono">{detailInc.category || '—'}</span></div>
              </div>

              {detailInc.description && (
                <div style={{ marginBottom: 12 }}>
                  <strong>Description:</strong> <span className="dim">{detailInc.description}</span>
                </div>
              )}

              {detailInc.category === 'SERVICE_UNAVAILABLE' && detailInc.service_name && (
                <div className="banner-info" style={{ marginBottom: 12, fontSize: 12 }}>
                  <strong>Note — 2 separate steps while in <code>SIMULATION_ONLY</code> mode:</strong>
                  <div style={{ marginTop: 4 }}>
                    1. Restart the stopped Docker container so the service comes back <strong>UP</strong>:{' '}
                    <code className="mono">{`docker start cinebook-${detailInc.service_name}`}</code>
                  </div>
                  <div style={{ marginTop: 2 }}>
                    2. <strong>Resolve Incident</strong> only marks the record <code>RESOLVED</code> in AURA-Ops (it does not restart Docker automatically).
                  </div>
                </div>
              )}

              {canOperate && allowedTransitions.length > 0 && (
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center', marginBottom: 14, padding: 10, borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)' }}>
                  <input
                    className="input"
                    style={{ flex: '1 1 220px' }}
                    placeholder="Status change rationale (optional)..."
                    value={rationale}
                    onChange={(e) => setRationale(e.target.value)}
                  />
                  {allowedTransitions.map((target) => {
                    const label = target === 'INVESTIGATING' ? 'Investigate' : (target === 'RESOLVED' ? 'Resolve Incident' : (target === 'ACKNOWLEDGED' ? 'Acknowledge' : `Mark ${target}`));
                    return (
                      <button
                        key={target}
                        type="button"
                        className="btn btn-sm btn-primary"
                        style={target === 'RESOLVED' ? { background: '#16a34a', borderColor: '#16a34a', color: '#fff' } : undefined}
                        disabled={busyTransition}
                        onClick={() => handleTransition(detailInc.incident_id, target)}
                      >
                        {label}
                      </button>
                    );
                  })}
                </div>
              )}

              <div>
                <strong style={{ fontSize: 12 }}>Incident Activity Timeline ({timeline.length})</strong>
                {timeline.length === 0 ? (
                  <div className="dim mt" style={{ fontSize: 12 }}>No activity events persisted for this incident yet.</div>
                ) : (
                  <div className="table-wrap mt">
                    <table>
                      <thead><tr><th>Timestamp</th><th>Event</th><th>Actor</th><th>Summary</th></tr></thead>
                      <tbody>
                        {timeline.map((ev, idx) => (
                          <tr key={`${ev.type}-${ev.ts}-${idx}`}>
                            <td className="dim" style={{ fontSize: 11 }}>{fmtTime(ev.ts)}</td>
                            <td className="mono" style={{ fontSize: 11 }}>{ev.type}</td>
                            <td className="mono" style={{ fontSize: 11 }}>{ev.actor || 'system'}</td>
                            <td style={{ fontSize: 12 }}>{ev.summary || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </aside>
      )}
    </div>
  );
}
