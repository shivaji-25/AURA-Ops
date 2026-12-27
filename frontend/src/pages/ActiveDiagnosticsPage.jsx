import React, { useMemo, useState } from 'react';
import {
  FileSearch, GitBranch, Play, RefreshCw, Search, Wrench, X, Zap,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

const FRIENDLY_PROBE = {
  probe_service_health: 'Service Health Check',
  probe_jvm_resources: 'CPU and Memory Check',
  probe_hikari_pool: 'Database Connection Pool Check',
  probe_http_error_dist: 'HTTP Error Check',
  probe_exception_logs: 'Application Error Check',
  probe_detailed_traces: 'Request Trace Check',
};

function friendlyProbe(code, fallback) {
  if (FRIENDLY_PROBE[code]) return FRIENDLY_PROBE[code];
  if (fallback) return fallback;
  return String(code || 'Check').replace(/^probe_/, '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function friendlyCause(causeCode) {
  if (!causeCode) return 'Unknown';
  const [cat, svc] = String(causeCode).split(':');
  const label = String(cat || causeCode).replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  return svc ? `${label} (${svc})` : label;
}

function topBelief(beliefsObj) {
  const entries = Object.entries(beliefsObj || {});
  if (entries.length === 0) return null;
  entries.sort((a, b) => Number(b[1]) - Number(a[1]));
  return { cause: entries[0][0], value: Number(entries[0][1]) };
}

export function ActiveDiagnosticsPage({
  incidents = [],
  selectedIncidentId = null,
  onSelectIncident,
  probes = [],
  uncertainty = null,
  utilities = null,
  history = [],
  sessionDetail = null,
  missingRca = false,
  loading = false,
  userRole = 'VIEWER',
  backendUnavailable = false,
  lastUpdated = null,
  busyRun = false,
  onRefresh,
  onRunDiagnostics,
  onSelectSession,
  onNavigate,
}) {
  const [searchText, setSearchText] = useState('');
  const [showAllSessions, setShowAllSessions] = useState(false);
  const [detailExec, setDetailExec] = useState(null);

  const canRun = ['OPERATOR', 'ADMIN', 'SYSTEM_AGENT'].includes(String(userRole).toUpperCase());

  const filteredIncidents = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return incidents;
    return incidents.filter((inc) => (
      String(inc.incident_id).includes(q)
      || String(inc.title || '').toLowerCase().includes(q)
      || String(inc.service_name || '').toLowerCase().includes(q)
    ));
  }, [incidents, searchText]);

  const currentInc = useMemo(
    () => incidents.find((i) => Number(i.incident_id) === Number(selectedIncidentId)) || null,
    [incidents, selectedIncidentId],
  );

  const sess = sessionDetail?.session || null;
  const execs = sessionDetail?.executions || [];
  const execByProbe = useMemo(() => {
    const m = {};
    execs.forEach((e) => { m[e.probe_code] = e; });
    return m;
  }, [execs]);

  const utilByProbe = useMemo(() => {
    const m = {};
    (utilities?.probes || []).forEach((u) => { m[u.probe_code] = u; });
    return m;
  }, [utilities]);

  const eligibleCount = useMemo(
    () => (utilities?.probes || []).filter((u) => u.eligible).length,
    [utilities],
  );

  const targetService = uncertainty?.target_service || utilities?.target_service || currentInc?.service_name || null;
  const diagStatus = missingRca
    ? 'RCA_REQUIRED'
    : (sess?.status || (utilities?.selection_status === 'SELECTED' ? 'READY' : (utilities?.selection_status || 'NOT_STARTED')));

  const recommendedCode = utilities?.selected_probe_code || null;
  const recommendedProbe = recommendedCode ? probes.find((p) => p.probe_code === recommendedCode) : null;

  const initTop = topBelief(sess?.initial_beliefs_json || uncertainty?.beliefs);
  const finalTop = topBelief(sess?.final_beliefs_json);
  const initH = sess?.initial_entropy_bits != null ? Number(sess.initial_entropy_bits) : (uncertainty?.uncertainty?.entropy_bits != null ? Number(uncertainty.uncertainty.entropy_bits) : null);
  const finalH = sess?.final_entropy_bits != null ? Number(sess.final_entropy_bits) : null;
  const deltaH = initH != null && finalH != null ? initH - finalH : null;

  const combinedChecks = useMemo(() => {
    return probes.map((p) => {
      const util = utilByProbe[p.probe_code];
      const ex = execByProbe[p.probe_code];
      let status = 'AVAILABLE';
      if (ex) status = ex.exec_status === 'FAILED' ? 'FAILED' : 'COMPLETED';
      else if (p.probe_code === recommendedCode && util?.eligible !== false) status = 'RECOMMENDED';
      else if (util && !util.eligible) status = 'UNAVAILABLE';
      return { probe: p, util, ex, status };
    });
  }, [probes, utilByProbe, execByProbe, recommendedCode]);

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Showing last received diagnostics data.
        </div>
      )}

      {/* SECTION 1 — HEADER & SEARCHABLE INCIDENT SELECTOR */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <Zap size={18} />
              <strong style={{ fontSize: 16 }}>Active Diagnostics</strong>
              <Badge value={diagStatus} />
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Affected Service: <strong className="mono">{targetService || '—'}</strong>
              {' · '}Updated: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
            </div>
          </div>

          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search incidents"
                placeholder="Search incidents..."
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', width: 155 }}
              />
            </div>
            <select
              aria-label="Select incident"
              value={selectedIncidentId || ''}
              onChange={(e) => e.target.value && onSelectIncident && onSelectIncident(Number(e.target.value))}
              style={{ maxWidth: 250 }}
            >
              <option value="">Select incident...</option>
              {filteredIncidents.map((inc) => (
                <option key={inc.incident_id} value={inc.incident_id}>
                  #{inc.incident_id} — {inc.title} ({inc.service_name || 'unknown'})
                </option>
              ))}
            </select>
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!canRun || !selectedIncidentId || missingRca || busyRun}
              title={
                !canRun
                  ? 'Requires OPERATOR role or higher'
                  : (missingRca ? 'Run Root-Cause Analysis first' : 'Execute bounded read-only diagnostics')
              }
              onClick={() => onRunDiagnostics && selectedIncidentId && onRunDiagnostics(selectedIncidentId)}
            >
              <Play size={12} /> {busyRun ? 'Running...' : 'Run Diagnostics'}
            </button>
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="diag-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        <div className="card">
          <div className="card-title">Selected Incident</div>
          <div className="kpi-val mono">{selectedIncidentId ? `#${selectedIncidentId}` : 'N/A'}</div>
          <div className="dim" style={{ fontSize: 11 }}>{currentInc?.incident_key || 'Select an incident'}</div>
        </div>
        <div className="card">
          <div className="card-title">Affected Service</div>
          <div className="kpi-val mono" style={{ fontSize: 16 }}>{targetService || 'N/A'}</div>
          <div className="dim" style={{ fontSize: 11 }}>{currentInc?.severity || '—'}</div>
        </div>
        <div className="card">
          <div className="card-title">Diagnostic Status</div>
          <div style={{ marginTop: 8 }}><Badge value={diagStatus} /></div>
          <div className="dim" style={{ fontSize: 11, marginTop: 6 }}>{sess?.stopping_reason || 'Read-only policy'}</div>
        </div>
        <div className="card">
          <div className="card-title">Available Checks</div>
          <div className="kpi-val">{utilities ? eligibleCount : 'N/A'}</div>
          <div className="dim" style={{ fontSize: 11 }}>Eligible of {probes.length} registered</div>
        </div>
        <div className="card">
          <div className="card-title">Completed Checks</div>
          <div className="kpi-val">{sess ? sess.probes_executed : 0}</div>
          <div className="dim" style={{ fontSize: 11 }}>{sess ? sess.session_id : 'No session yet'}</div>
        </div>
      </div>

      {loading && <div className="banner-info mt">Loading diagnostics context for Incident #{selectedIncidentId}...</div>}

      {/* SECTION 3 — INVESTIGATION SUMMARY */}
      <div className="card mt">
        <div className="card-title">
          <span>Investigation Summary</span>
          {missingRca && selectedIncidentId && onNavigate && (
            <button type="button" className="btn btn-sm" onClick={() => onNavigate('rca', selectedIncidentId)}>
              <GitBranch size={12} /> Open Root-Cause Analysis
            </button>
          )}
        </div>
        {!selectedIncidentId ? (
          <div className="empty">Select an incident above to inspect diagnostic options.</div>
        ) : missingRca ? (
          <div className="banner-info">
            Root-cause analysis is required before this investigation can begin. Run Root-Cause Analysis for Incident #{selectedIncidentId} first.
          </div>
        ) : (
          <div className="grid grid-2" style={{ gap: 12, fontSize: 13, lineHeight: 1.55 }}>
            <div>
              <div><span className="dim">Incident:</span> <strong>{currentInc?.title || `#${selectedIncidentId}`}</strong></div>
              <div><span className="dim">Affected Service:</span> <strong className="mono">{targetService || '—'}</strong></div>
              <div><span className="dim">Current Suspected Cause:</span> <strong>{initTop ? friendlyCause(finalTop?.cause || initTop.cause) : 'Uncertain'}</strong></div>
            </div>
            <div>
              <div><span className="dim">Uncertainty Status:</span> <strong>{initH != null ? (initH > 1.5 ? 'High uncertainty — multiple causes plausible' : (initH > 0.75 ? 'Moderate uncertainty' : 'Low remaining uncertainty')) : 'Unavailable'}</strong></div>
              <div><span className="dim">Recommended Next Check:</span> <strong>{recommendedProbe ? friendlyProbe(recommendedProbe.probe_code, recommendedProbe.name) : (sess?.stopping_reason || utilities?.selection_status || 'None eligible')}</strong></div>
              <div className="dim" style={{ fontSize: 11.5 }}>Why needed: Read-only checks collect targeted observations to distinguish between competing suspected causes.</div>
            </div>
          </div>
        )}
      </div>

      {/* SECTION 4 — AVAILABLE DIAGNOSTIC CHECKS */}
      <div className="card mt">
        <div className="card-title"><span>Available Diagnostic Checks ({combinedChecks.length})</span></div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Check Name</th>
                <th>Purpose</th>
                <th>Target Service</th>
                <th>Source</th>
                <th>Status</th>
                <th>Result / Note</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {combinedChecks.map(({ probe, util, ex, status }) => (
                <tr key={probe.probe_code}>
                  <td style={{ fontWeight: 600 }}>{friendlyProbe(probe.probe_code, probe.name)}</td>
                  <td className="muted" style={{ fontSize: 12 }}>{probe.purpose}</td>
                  <td className="mono">{ex?.target_service || targetService || '—'}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{probe.adapter_type}</td>
                  <td><Badge value={status} /></td>
                  <td style={{ fontSize: 12, maxWidth: 260 }}>
                    {ex ? ex.summary_redacted : (status === 'UNAVAILABLE' ? (util?.exclusion_reason || 'Not eligible') : (status === 'RECOMMENDED' ? 'Highest utility check' : 'Ready'))}
                  </td>
                  <td>
                    {ex ? (
                      <button type="button" className="btn btn-sm" onClick={() => setDetailExec(ex)}>View Details</button>
                    ) : (
                      <span className="dim" style={{ fontSize: 11 }}>—</span>
                    )}
                  </td>
                </tr>
              ))}
              {combinedChecks.length === 0 && <tr><td colSpan={7} className="empty">No diagnostic checks registered.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION 5 — BEFORE AND AFTER INVESTIGATION */}
      <div className="card mt">
        <div className="card-title"><span>Before and After Investigation</span></div>
        {!sess && !uncertainty ? (
          <div className="empty">No investigation results available yet for this incident.</div>
        ) : (
          <div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Metric</th><th>Before Investigation</th><th>After Investigation</th></tr>
                </thead>
                <tbody>
                  <tr>
                    <td>Leading Candidate</td>
                    <td>{initTop ? friendlyCause(initTop.cause) : 'N/A'}</td>
                    <td>{finalTop ? friendlyCause(finalTop.cause) : 'Not executed yet'}</td>
                  </tr>
                  <tr>
                    <td>Model-Based Belief Estimate <span className="dim" style={{ fontSize: 11 }}>({sess?.belief_provenance || uncertainty?.belief_provenance || 'HEURISTIC'})</span></td>
                    <td className="mono">{initTop ? `${(initTop.value * 100).toFixed(1)}%` : 'N/A'}</td>
                    <td className="mono">{finalTop ? `${(finalTop.value * 100).toFixed(1)}%` : 'N/A'}</td>
                  </tr>
                  <tr>
                    <td>Uncertainty Level</td>
                    <td className="mono">{initH != null ? `${initH.toFixed(4)} bits` : 'N/A'}</td>
                    <td className="mono" style={{ color: deltaH != null ? (deltaH > 0 ? '#22c55e' : (deltaH < 0 ? '#ef4444' : '#94a3b8')) : undefined }}>
                      {finalH != null ? `${finalH.toFixed(4)} bits${deltaH != null ? ` (${deltaH > 0 ? `−${deltaH.toFixed(4)}` : (deltaH < 0 ? `+${Math.abs(deltaH).toFixed(4)} increased` : 'unchanged')})` : ''}` : 'N/A'}
                    </td>
                  </tr>
                  <tr>
                    <td>Additional Evidence Collected</td>
                    <td className="mono">0</td>
                    <td className="mono">{execs.filter((e) => e.evidence_id != null).length}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="dim mt" style={{ fontSize: 11 }}>
              Model-based heuristic/prior beliefs are NOT experimentally calibrated probabilities. Low uncertainty does not prove causation.
            </div>

            <details className="mt" style={{ fontSize: 12 }}>
              <summary style={{ cursor: 'pointer', color: '#94a3b8' }}>Research Details (collapsed by default)</summary>
              <div className="grid grid-3 mt" style={{ gap: 8 }}>
                <div>Initial entropy: <span className="mono">{initH != null ? `${initH.toFixed(4)} bits` : 'N/A'}</span></div>
                <div>Final entropy: <span className="mono">{finalH != null ? `${finalH.toFixed(4)} bits` : 'N/A'}</span></div>
                <div>Strategy: <span className="mono">{sess?.strategy || 'IG_OVER_COST'}</span></div>
                <div>Total cost spent: <span className="mono">{sess ? Number(sess.total_cost_spent).toFixed(2) : '0.00'}</span></div>
                <div>Stopping reason: <span className="mono">{sess?.stopping_reason || 'N/A'}</span></div>
                <div>Likelihood version: <span className="mono">{utilities?.likelihood_version || '—'}</span></div>
              </div>
            </details>
          </div>
        )}
      </div>

      {/* SECTION 6 — RECENT DIAGNOSTIC HISTORY */}
      <div className="card mt">
        <div className="card-title">
          <span>Recent Diagnostic History ({execs.length} checks in current session)</span>
          {history.length > 1 && (
            <button type="button" className="btn btn-sm" onClick={() => setShowAllSessions((v) => !v)}>
              {showAllSessions ? 'Hide Previous Sessions' : `Previous Sessions (${history.length})`}
            </button>
          )}
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Timestamp</th><th>Service</th><th>Diagnostic Check</th><th>Result Summary</th><th>Status</th><th>Duration</th><th>Actions</th></tr>
            </thead>
            <tbody>
              {execs.slice(0, 5).map((e) => (
                <tr key={e.execution_id}>
                  <td className="dim mono">{fmtTime(e.executed_at)}</td>
                  <td className="mono">{e.target_service}</td>
                  <td style={{ fontWeight: 600 }}>{friendlyProbe(e.probe_code)}</td>
                  <td style={{ fontSize: 12, maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{e.summary_redacted}</td>
                  <td><Badge value={e.exec_status || e.outcome_label} /></td>
                  <td className="mono">{Number(e.duration_ms || 0).toFixed(0)} ms</td>
                  <td><button type="button" className="btn btn-sm" onClick={() => setDetailExec(e)}>View Details</button></td>
                </tr>
              ))}
              {execs.length === 0 && <tr><td colSpan={7} className="empty">No diagnostic checks executed for this incident yet.</td></tr>}
            </tbody>
          </table>
        </div>

        {showAllSessions && history.length > 1 && (
          <div className="row mt" style={{ gap: 8, flexWrap: 'wrap', paddingTop: 10, borderTop: '1px solid rgba(148,163,184,0.16)' }}>
            <span className="dim" style={{ fontSize: 12 }}>Load session:</span>
            {history.map((h) => (
              <button
                key={h.session_id}
                type="button"
                className={`btn btn-sm ${sess?.session_id === h.session_id ? 'btn-primary' : ''}`}
                onClick={() => onSelectSession && onSelectSession(h.session_id)}
              >
                {h.session_id} ({h.probes_executed} checks)
              </button>
            ))}
          </div>
        )}
      </div>

      {/* ON-DEMAND RESULT DETAILS SIDE DRAWER */}
      {detailExec && (
        <div
          role="dialog"
          aria-label="Diagnostic result details"
          style={{
            position: 'fixed', top: 0, right: 0, bottom: 0, width: 'min(460px, 100vw)',
            background: '#0b1220', borderLeft: '1px solid rgba(56,189,248,0.45)',
            zIndex: 60, overflowY: 'auto', padding: 18, boxShadow: '-8px 0 32px rgba(0,0,0,0.55)',
          }}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
            <strong style={{ fontSize: 15 }}>{friendlyProbe(detailExec.probe_code)}</strong>
            <button type="button" className="btn btn-sm" onClick={() => setDetailExec(null)}><X size={13} /> Close</button>
          </div>
          <div style={{ fontSize: 12.5, lineHeight: 1.6 }}>
            <div className="grid grid-2" style={{ gap: 8, marginBottom: 12 }}>
              <div><span className="dim">Session:</span> <span className="mono">{sess?.session_id || '—'}</span></div>
              <div><span className="dim">Target Service:</span> <strong className="mono">{detailExec.target_service}</strong></div>
              <div><span className="dim">Observed At:</span> <span className="mono">{fmtTime(detailExec.executed_at)}</span></div>
              <div><span className="dim">Duration:</span> <span className="mono">{Number(detailExec.duration_ms || 0).toFixed(1)} ms</span></div>
              <div><span className="dim">Outcome:</span> <Badge value={detailExec.outcome_label} /></div>
              <div><span className="dim">Evidence ID:</span> <span className="mono">{detailExec.evidence_id ? `EVD-${detailExec.evidence_id}` : 'None'}</span></div>
              <div><span className="dim">Uncertainty Before:</span> <span className="mono">{Number(detailExec.entropy_before_bits).toFixed(4)} bits</span></div>
              <div><span className="dim">Uncertainty After:</span> <span className="mono">{Number(detailExec.entropy_after_bits).toFixed(4)} bits</span></div>
            </div>
            <div className="card" style={{ padding: 10, marginBottom: 12 }}>
              <div className="card-title"><span>Result Summary (Redacted)</span></div>
              <div>{detailExec.summary_redacted}</div>
            </div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              {selectedIncidentId && onNavigate && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('evidence', selectedIncidentId)}>
                    <FileSearch size={12} /> View Evidence
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('rca', selectedIncidentId)}>
                    <GitBranch size={12} /> View Updated RCA
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('recommendations', selectedIncidentId)}>
                    <Wrench size={12} /> View Recommendations
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
