import React from 'react';
import { Activity, AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert } from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

export function OverviewPage({ data, onRefresh, onNavigate }) {
  const svcs = data.services || [];
  const upCount = svcs.filter((s) => s.health_status === 'UP').length;
  const downCount = svcs.filter((s) => s.health_status === 'DOWN').length;
  const unknownCount = svcs.filter((s) => !s.health_status || s.health_status === 'UNKNOWN').length;
  const incidents = data.incidents || [];
  const anomalies = data.anomalies || [];
  const invSum = data.invariantsSummary || {};
  const approvals = (data.approvals || []).filter((a) => a.status === 'PENDING');

  return (
    <div>
      <div className="grid grid-4">
        <div className="card">
          <div className="card-title"><span>Services Healthy (UP)</span><CheckCircle2 size={15} color={downCount > 0 ? '#ef4444' : '#22c55e'} /></div>
          <div className="kpi-val">{upCount} / {svcs.length || 9}</div>
          <div className="kpi-sub">
            {unknownCount} UNKNOWN (no exporter){downCount > 0 ? ` • ${downCount} DOWN` : ''}
          </div>
        </div>
        <div className="card">
          <div className="card-title"><span>Incidents Tracked</span><AlertTriangle size={15} color="#f59e0b" /></div>
          <div className="kpi-val">{incidents.length}</div>
          <div className="kpi-sub">{incidents.filter((i) => i.status === 'OPEN').length} currently OPEN</div>
        </div>
        <div className="card">
          <div className="card-title"><span>Detected Anomalies</span><Activity size={15} color="#38bdf8" /></div>
          <div className="kpi-val">{anomalies.length}</div>
          <div className="kpi-sub">Threshold, Z-Score, IF &amp; Invariants</div>
        </div>
        <div className="card">
          <div className="card-title"><span>Behavioral Invariants</span><ShieldAlert size={15} color="#a78bfa" /></div>
          <div className="kpi-val">{invSum.total_registered ?? 11}</div>
          <div className="kpi-sub">{invSum.live_executable ?? 1} live API • {invSum.requires_ro_db_approval ?? 8} RO-DB pending</div>
        </div>
      </div>

      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title">
            <span>Service Health Matrix</span>
            <button className="btn btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
          </div>
          <div className="grid grid-3" style={{ gap: 10 }}>
            {svcs.map((s) => (
              <div key={s.service_id || s.name} style={{ padding: 10, borderRadius: 8, background: 'var(--bg-elev)', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 600, fontSize: 13 }}>{s.name}</div>
                <div className="row mt" style={{ marginTop: 6, justifyContent: 'space-between' }}>
                  <Badge value={s.health_status} />
                  <span className="dim mono" style={{ fontSize: 11 }}>{s.port ? `:${s.port}` : 'internal'}</span>
                </div>
              </div>
            ))}
            {svcs.length === 0 && <div className="empty">Connect a valid JWT token to load live services.</div>}
          </div>
        </div>

        <div className="card">
          <div className="card-title">
            <span>Pending Human Approvals</span>
            <button className="btn btn-sm" onClick={() => onNavigate('approvals')}>Open Center</button>
          </div>
          {approvals.length === 0 ? (
            <div className="empty">No pending simulation approvals.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Approval</th><th>Incident</th><th>Status</th><th>Expires</th></tr></thead>
                <tbody>
                  {approvals.slice(0, 6).map((a) => (
                    <tr key={a.approval_id}>
                      <td className="mono">{a.approval_uid}</td>
                      <td>#{a.incident_id}</td>
                      <td><Badge value={a.status} /></td>
                      <td className="dim">{fmtTime(a.expires_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="card mt">
        <div className="card-title">
          <span>Recent Incidents</span>
          <button className="btn btn-sm" onClick={() => onNavigate('incidents')}>View All</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Title</th><th>Source</th><th>Severity</th><th>Status</th><th>Started</th></tr></thead>
            <tbody>
              {incidents.slice(0, 6).map((inc) => (
                <tr key={inc.incident_id}>
                  <td className="mono">#{inc.incident_id}</td>
                  <td>{inc.title}</td>
                  <td><Badge value={inc.source} /></td>
                  <td><Badge value={inc.severity} /></td>
                  <td><Badge value={inc.status} /></td>
                  <td className="dim">{fmtTime(inc.started_at)}</td>
                </tr>
              ))}
              {incidents.length === 0 && <tr><td colSpan={6} className="empty">No incidents loaded.</td></tr>}
            </tbody>
          </table>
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
