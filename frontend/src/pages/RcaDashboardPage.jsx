import React, { useMemo, useState } from 'react';
import {
  ChevronDown, ChevronRight, FileSearch, GitBranch, History,
  Play, RefreshCw, Search, Wrench, Zap,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

const FRIENDLY_CAUSE = {
  CPU_SATURATION: 'CPU Saturation',
  MEMORY_PRESSURE: 'Memory Pressure',
  DB_POOL_EXHAUSTION: 'Database Connection Pool Exhaustion',
  SLOW_DATABASE: 'Slow Database Queries',
  DOWNSTREAM_LATENCY: 'Slow Dependent Service',
  SERVICE_UNAVAILABLE: 'Service Unavailable',
  NETWORK_DELAY: 'Network Delay / Timeout',
  APP_EXCEPTION: 'Application Error',
  EXCESSIVE_LOAD: 'Excessive Request Load',
  DEPENDENCY_FAILURE: 'Dependency Failure',
  UNKNOWN_CAUSE: 'Insufficient Evidence / Unknown Cause',
  DATA_CONSISTENCY_VIOLATION: 'Data Consistency Violation',
  CROSS_SERVICE_TX_MISMATCH: 'Cross-Service Transaction Mismatch',
  TX_ROLLBACK_STATE_LOSS: 'Transaction Rollback State Loss',
  BUSINESS_RULE_VIOLATION: 'Business Rule Violation',
  AUTHORIZATION_POLICY_BYPASS: 'Authorization Policy Violation',
  TEMPORAL_SCHEDULING_CONFLICT: 'Scheduling Conflict',
  VALIDATION_GAP: 'Input Validation Anomaly',
  SETTLEMENT_OVERPAYMENT_RISK: 'Settlement Overpayment Risk',
  CONFIG_INTEGRITY_VIOLATION: 'Configuration Integrity Violation',
};

function friendlyCause(cat) {
  return FRIENDLY_CAUSE[cat] || String(cat || 'Unknown').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function leadLabel(analysis, topCandidate) {
  if (!analysis) return 'Analysis Not Started';
  if (analysis.analysis_status === 'INSUFFICIENT_EVIDENCE' || !topCandidate || topCandidate.cause_category === 'UNKNOWN_CAUSE') {
    return 'Insufficient Evidence';
  }
  if (topCandidate.is_tied || topCandidate.is_dependency_only) {
    return 'Multiple Possible Causes';
  }
  return friendlyCause(topCandidate.cause_category);
}

function obsSourceLabel(src) {
  if (src === 'ANOMALY') return 'First detected anomaly';
  if (src === 'EVIDENCE') return 'Earliest recorded evidence';
  if (src === 'INCIDENT_START') return 'Incident recorded time (exact start unknown)';
  return 'Unknown';
}

function nodeRingColor(name, { primaryService, suspectedSet, liveMap, selectedNode }) {
  if (selectedNode === name) return '#3b82f6';
  const live = liveMap[name];
  if (live === 'DOWN') return '#ef4444';
  if (live === 'DEGRADED' || name === primaryService) return '#f97316';
  if (live === 'UP') return '#22c55e';
  if (suspectedSet.has(name)) return '#eab308';
  return '#64748b';
}

/**
 * Focused dependency map showing ONLY nodes and edges relevant to the selected incident:
 * affected service, direct upstream/downstream dependencies, suspected candidate services,
 * and related mysql-db dependency where connected. Preserves safe cycle handling.
 */
function FocusedDependencyMap({ graph, primaryService, suspectedServices = [], liveHealth, onSelectService }) {
  const [selectedNode, setSelectedNode] = useState(null);
  const [fitAll, setFitAll] = useState(false);

  const liveMap = useMemo(() => {
    const m = {};
    (liveHealth?.items || []).forEach((item) => {
      m[item.service_name || item.name] = item.health_status;
    });
    return m;
  }, [liveHealth]);

  const suspectedSet = useMemo(() => new Set(suspectedServices), [suspectedServices]);
  const allNodes = graph?.nodes || [];
  const allEdges = graph?.edges || [];

  const { nodes, edges, positions } = useMemo(() => {
    const relevant = new Set();
    if (primaryService) relevant.add(primaryService);
    suspectedServices.forEach((s) => relevant.add(s));
    if (primaryService || suspectedServices.length > 0) {
      allEdges.forEach((e) => {
        if (relevant.has(e.source) || relevant.has(e.target)) {
          relevant.add(e.source);
          relevant.add(e.target);
        }
      });
    }
    const filteredNodes = (!fitAll && relevant.size > 0)
      ? allNodes.filter((n) => relevant.has(n.name))
      : allNodes;
    const nodeNames = new Set(filteredNodes.map((n) => n.name));
    const filteredEdges = allEdges.filter((e) => nodeNames.has(e.source) && nodeNames.has(e.target));

    // Deterministic layered layout (Upstream -> Affected -> Downstream/DB)
    const upstream = [];
    const center = [];
    const downstream = [];
    filteredNodes.forEach((n) => {
      if (n.name === primaryService) center.push(n.name);
      else if (filteredEdges.some((e) => e.source === n.name && e.target === primaryService)) upstream.push(n.name);
      else downstream.push(n.name);
    });
    const pos = {};
    const placeCol = (list, x) => {
      const gap = 220 / Math.max(list.length, 1);
      list.forEach((name, idx) => {
        pos[name] = { x, y: Math.round(45 + gap * (idx + 0.5)) };
      });
    };
    placeCol(upstream, 100);
    placeCol(center.length ? center : filteredNodes.slice(0, 1).map((n) => n.name), 300);
    placeCol(downstream.filter((n) => !pos[n]), 500);
    return { nodes: filteredNodes, edges: filteredEdges, positions: pos };
  }, [allNodes, allEdges, primaryService, suspectedServices, fitAll]);

  const connected = useMemo(() => {
    if (!selectedNode) return { upstream: [], downstream: [] };
    return {
      upstream: edges.filter((e) => e.target === selectedNode).map((e) => e.source),
      downstream: edges.filter((e) => e.source === selectedNode).map((e) => e.target),
    };
  }, [selectedNode, edges]);

  return (
    <div>
      <div className="row" style={{ justifyContent: 'space-between', marginBottom: 8, flexWrap: 'wrap', gap: 6 }}>
        <div className="row" style={{ gap: 10, fontSize: 11, flexWrap: 'wrap' }}>
          <span><span style={{ color: '#22c55e' }}>●</span> Healthy</span>
          <span><span style={{ color: '#ef4444' }}>●</span> Unavailable</span>
          <span><span style={{ color: '#f97316' }}>●</span> Degraded/Affected</span>
          <span><span style={{ color: '#eab308' }}>◎</span> Suspected</span>
          <span><span style={{ color: '#64748b' }}>●</span> Unknown</span>
        </div>
        <div className="row" style={{ gap: 6 }}>
          <button type="button" className="btn btn-sm" onClick={() => setFitAll((v) => !v)}>
            {fitAll ? 'Focus Incident' : 'Show Full Graph'}
          </button>
          <button type="button" className="btn btn-sm" onClick={() => setSelectedNode(null)}>
            Fit
          </button>
        </div>
      </div>

      {nodes.length === 0 ? (
        <div className="empty">No dependency relationships available for this incident.</div>
      ) : (
        <div style={{ overflow: 'auto', background: '#0b1220', borderRadius: 8, border: '1px solid rgba(148,163,184,0.16)', padding: 6 }}>
          <svg width="100%" viewBox="0 0 600 290" style={{ minHeight: 230, display: 'block' }} role="img" aria-label="Affected Service Dependency Map">
            <defs>
              <marker id="rcaDirArrow" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b" />
              </marker>
            </defs>
            {edges.map((e, i) => {
              const p1 = positions[e.source];
              const p2 = positions[e.target];
              if (!p1 || !p2) return null;
              const isRel = selectedNode && (e.source === selectedNode || e.target === selectedNode);
              const isSuspect = suspectedSet.has(e.target) || e.source === primaryService;
              return (
                <line
                  key={`${e.source}-${e.target}-${i}`}
                  x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y}
                  stroke={isRel ? '#38bdf8' : (isSuspect ? '#eab308' : '#475569')}
                  strokeWidth={isRel ? 2.4 : (isSuspect ? 1.8 : 1.2)}
                  strokeOpacity={isRel || !selectedNode ? 0.85 : 0.25}
                  strokeDasharray={e.relationship_kind === 'RUNTIME_OBSERVED' ? 'none' : '4 3'}
                  markerEnd="url(#rcaDirArrow)"
                />
              );
            })}
            {nodes.map((n) => {
              const p = positions[n.name] || { x: 300, y: 145 };
              const ring = nodeRingColor(n.name, { primaryService, suspectedSet, liveMap, selectedNode });
              const isAffected = n.name === primaryService;
              const isSuspected = suspectedSet.has(n.name);
              return (
                <g key={n.name} style={{ cursor: 'pointer' }} onClick={() => setSelectedNode((cur) => (cur === n.name ? null : n.name))}>
                  <circle cx={p.x} cy={p.y} r={isAffected ? 20 : 16} fill="#0f172a" stroke={ring} strokeWidth={isAffected ? 3.5 : 2.5} />
                  {isSuspected && (
                    <circle cx={p.x} cy={p.y} r={24} fill="none" stroke="#eab308" strokeDasharray="3 3" strokeWidth={1.6} />
                  )}
                  <text x={p.x} y={p.y + 33} textAnchor="middle" fill="#e2e8f0" fontSize={10.5} fontFamily="monospace">
                    {n.name}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}

      {selectedNode && (
        <div className="row mt" style={{ gap: 10, fontSize: 12, flexWrap: 'wrap', justifyContent: 'space-between' }}>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
            <strong className="mono">{selectedNode}</strong>
            <Badge value={liveMap[selectedNode] || 'UNKNOWN'} />
            {selectedNode === primaryService && <Badge value="AFFECTED" />}
            {suspectedSet.has(selectedNode) && <span className="badge" style={{ background: 'rgba(234,179,8,0.2)', color: '#fde047' }}>SUSPECTED</span>}
            <span className="dim">Up: {connected.upstream.join(', ') || 'none'} · Down: {connected.downstream.join(', ') || 'none'}</span>
          </div>
          {onSelectService && (
            <button type="button" className="btn btn-sm" onClick={() => onSelectService(selectedNode)}>View Service</button>
          )}
        </div>
      )}
      <div className="dim mt" style={{ fontSize: 11 }}>
        Showing {nodes.length} of {graph?.node_count ?? allNodes.length} services · {edges.length} edges · Cycles handled: {(graph?.cycles || []).length}. Suspected nodes are NOT confirmed failures.
      </div>
    </div>
  );
}

export function RcaDashboardPage({
  incidents = [],
  incidentsTotal = 0,
  filters = {},
  onFiltersChange,
  selectedIncidentId = null,
  onSelectIncident,
  context = null,
  contextLoading = false,
  liveHealth = null,
  userRole = 'VIEWER',
  backendUnavailable = false,
  lastUpdated = null,
  busyAction = null,
  onRefresh,
  onRunAnalysis,
  onSelectVersion,
  onNavigate,
  onOpenEvidence,
  onOpenServiceByName,
}) {
  const [showAllCandidates, setShowAllCandidates] = useState(false);
  const [expandedCode, setExpandedCode] = useState(null);
  const [showHistory, setShowHistory] = useState(false);

  const canAnalyze = ['OPERATOR', 'ADMIN', 'SYSTEM_AGENT'].includes(String(userRole).toUpperCase());

  const analysis = context?.analysis || null;
  const incident = context?.incident || null;
  const candidates = context?.candidates || [];
  const history = context?.history || [];
  const evidenceItems = context?.evidence_items || [];
  const evidenceCounts = context?.evidence_counts || { SUPPORTING: 0, CONTRADICTING: 0, MISSING: 0, NEUTRAL: 0 };
  const recommendations = context?.recommendations || [];
  const explanation = analysis?.explanation_json || {};
  const claims = explanation?.claims || {};
  const topCandidate = candidates[0] || null;

  const collectedTotal = (evidenceCounts.SUPPORTING || 0) + (evidenceCounts.CONTRADICTING || 0) + (evidenceCounts.NEUTRAL || 0);
  const missingReqCount = typeof context?.missing_evidence_count === 'number'
    ? context.missing_evidence_count
    : (topCandidate?.missing_evidence_json || []).length;

  const leadingText = leadLabel(analysis, topCandidate);
  const isUncertain = Boolean(
    analysis && (
      analysis.analysis_status === 'INSUFFICIENT_EVIDENCE'
      || topCandidate?.is_tied
      || topCandidate?.is_dependency_only
      || topCandidate?.cause_category === 'UNKNOWN_CAUSE'
    ),
  );

  const visibleCandidates = useMemo(
    () => (showAllCandidates ? candidates : candidates.slice(0, 5)),
    [candidates, showAllCandidates],
  );

  const compactEvidence = useMemo(() => {
    const sup = evidenceItems.filter((e) => (e.stance || '').toUpperCase() === 'SUPPORTING');
    const con = evidenceItems.filter((e) => (e.stance || '').toUpperCase() === 'CONTRADICTING');
    return [...sup.slice(0, 3), ...con.slice(0, 2)].slice(0, 5);
  }, [evidenceItems]);

  const relatedDep = useMemo(() => {
    if (!topCandidate || !incident) return 'None identified';
    if (topCandidate.service_name && topCandidate.service_name !== incident.service_name) return topCandidate.service_name;
    const paths = explanation?.dependency_paths || {};
    const firstKey = Object.keys(paths)[0];
    return firstKey || 'Same service (no external hop)';
  }, [topCandidate, incident, explanation]);

  const firstAbnormalTs = context?.first_abnormal_observed_at || incident?.started_at || null;
  const firstAbnormalSrc = context?.first_abnormal_source || (incident?.started_at ? 'INCIDENT_START' : null);

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Showing last received RCA state.
        </div>
      )}

      {/* SECTION 1 — HEADER & SEARCHABLE INCIDENT SELECTOR */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <GitBranch size={18} />
              <strong style={{ fontSize: 16 }}>Root-Cause Analysis</strong>
              <Badge value={context?.diagnosis_status || 'UNANALYZED'} />
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Affected Service: <strong className="mono">{incident?.service_name || '—'}</strong>
              {' · '}Last Run: <span className="mono">{analysis ? fmtTime(analysis.created_at) : 'Not started'}</span>
              {' · '}Refreshed: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
            </div>
          </div>

          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search incidents"
                placeholder="Search incidents..."
                value={filters.q || ''}
                onChange={(e) => onFiltersChange && onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', width: 165 }}
              />
            </div>
            <select
              aria-label="Select incident"
              value={selectedIncidentId || ''}
              onChange={(e) => e.target.value && onSelectIncident && onSelectIncident(Number(e.target.value))}
              style={{ maxWidth: 260 }}
            >
              <option value="">Select incident ({incidentsTotal})...</option>
              {incidents.map((inc) => (
                <option key={inc.incident_id} value={inc.incident_id}>
                  #{inc.incident_id} — {inc.title} ({inc.service_name || 'unknown'})
                </option>
              ))}
            </select>
            <label
              style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer' }}
              title="Include MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents"
            >
              <input
                type="checkbox"
                checked={filters.operational_only === false}
                onChange={(e) => onFiltersChange && onFiltersChange({ ...filters, operational_only: !e.target.checked, offset: 0 })}
              />
              Include test data
            </label>
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!canAnalyze || !selectedIncidentId || busyAction === 'analyze'}
              title={!canAnalyze ? 'Requires OPERATOR role or higher' : (!selectedIncidentId ? 'Select an incident first' : 'Run authorized RCA')}
              onClick={() => onRunAnalysis && selectedIncidentId && onRunAnalysis(selectedIncidentId)}
            >
              <Play size={12} /> {busyAction === 'analyze' ? 'Analyzing...' : 'Run Analysis'}
            </button>
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="rca-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))' }}>
        <div className="card">
          <div className="card-title">Selected Incident</div>
          <div className="kpi-val mono">{incident ? `#${incident.incident_id}` : (selectedIncidentId ? `#${selectedIncidentId}` : 'None')}</div>
          <div className="dim" style={{ fontSize: 11 }}>{incident?.incident_key || 'Select an incident'}</div>
        </div>
        <div className="card">
          <div className="card-title">Affected Service</div>
          <div className="kpi-val mono" style={{ fontSize: 17 }}>{incident?.service_name || '—'}</div>
          <div className="dim" style={{ fontSize: 11 }}>{incident?.severity || 'No severity'}</div>
        </div>
        <div className="card">
          <div className="card-title">Leading Suspected Cause</div>
          <div style={{ fontWeight: 700, fontSize: 14, marginTop: 6, color: isUncertain ? '#f59e0b' : (analysis ? '#38bdf8' : '#94a3b8') }}>
            {leadingText}
          </div>
          <div className="dim" style={{ fontSize: 11, marginTop: 2 }}>
            {topCandidate?.probability != null
              ? `Belief: ${(Number(topCandidate.probability) * 100).toFixed(1)}% (${topCandidate.belief_provenance})`
              : (analysis ? 'Heuristic ranking (not probability)' : 'Run Analysis to investigate')}
          </div>
        </div>
        <div className="card">
          <div className="card-title">Investigation Status</div>
          <div style={{ marginTop: 8 }}>
            <Badge value={context?.diagnosis_status || 'UNANALYZED'} />
          </div>
          <div className="dim" style={{ fontSize: 11, marginTop: 6 }}>
            {analysis ? `Version ${analysis.ranking_version} · iter #${analysis.iteration_no}` : 'Analysis Not Started'}
          </div>
        </div>
        <div className="card">
          <div className="card-title">Evidence Collected</div>
          <div className="kpi-val">{collectedTotal}</div>
          <div className="dim" style={{ fontSize: 11 }}>
            {evidenceCounts.SUPPORTING || 0} sup · {evidenceCounts.CONTRADICTING || 0} con · {missingReqCount} missing req
          </div>
        </div>
      </div>

      {contextLoading && <div className="banner-info mt">Loading investigation context for Incident #{selectedIncidentId}...</div>}

      {/* SECTION 3 — ROOT-CAUSE INVESTIGATION SUMMARY */}
      <div className="card mt">
        <div className="card-title">
          <span>Root-Cause Investigation Summary</span>
          {incident && <Badge value={incident.severity} />}
        </div>
        {!incident ? (
          <div className="empty">Select an incident above to view its investigation summary.</div>
        ) : (
          <div style={{ fontSize: 13, lineHeight: 1.55 }}>
            <div className="grid grid-3" style={{ gap: 10, marginBottom: 12 }}>
              <div><span className="dim">Incident:</span> <strong>{incident.title}</strong> <span className="mono dim">(#{incident.incident_id})</span></div>
              <div><span className="dim">Affected Service:</span> <strong className="mono">{incident.service_name || '—'}</strong></div>
              <div><span className="dim">Related Dependency:</span> <strong className="mono">{relatedDep}</strong></div>
              <div><span className="dim">First Abnormal Observation:</span> <span className="mono">{firstAbnormalTs ? fmtTime(firstAbnormalTs) : 'Unknown'}</span> <span className="dim" style={{ fontSize: 11 }}>({obsSourceLabel(firstAbnormalSrc)})</span></div>
              <div><span className="dim">Detection Timestamp:</span> <span className="mono">{incident.started_at ? fmtTime(incident.started_at) : 'Unknown'}</span></div>
              <div><span className="dim">Suspected Cause:</span> <strong>{leadingText}</strong></div>
            </div>

            {isUncertain && (
              <div className="banner-info" style={{ marginBottom: 10 }}>
                <strong>Remaining Uncertainty:</strong> Multiple causes remain possible or evidence is insufficient. Additional diagnostic evidence is required before confirming a cause.
              </div>
            )}

            <div className="grid grid-2" style={{ gap: 12 }}>
              <div>
                <strong>Observed Facts &amp; Correlated Symptoms</strong>
                <ul style={{ margin: '6px 0 0 18px' }}>
                  {(claims.OBSERVED_FACT || []).slice(0, 3).map((f, i) => <li key={`f-${i}`}>{f}</li>)}
                  {(claims.CORRELATION || []).slice(0, 2).map((c, i) => <li key={`c-${i}`} className="muted">{c}</li>)}
                  {!analysis && <li className="dim">Analysis not started yet — click Run Analysis to evaluate observations.</li>}
                </ul>
              </div>
              <div>
                <strong>Missing Evidence &amp; Limitations</strong>
                <ul style={{ margin: '6px 0 0 18px' }}>
                  <li>{missingReqCount > 0 ? `${missingReqCount} evidence requirement(s) were unavailable or missing during this run.` : 'No missing evidence requirements flagged.'}</li>
                  {(explanation.limitations || []).slice(0, 2).map((l, i) => <li key={`l-${i}`} className="dim">{l}</li>)}
                  {context?.diagnostic_summary && (
                    <li className="dim">Active diagnostic session {context.diagnostic_summary.session_id}: {context.diagnostic_summary.probes_executed} probe(s) executed ({context.diagnostic_summary.stopping_reason || 'COMPLETE'}).</li>
                  )}
                </ul>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* ROW 4 — CANDIDATE RANKING | AFFECTED DEPENDENCY MAP */}
      <div className="grid grid-2 mt">
        {/* SECTION 4 — ROOT-CAUSE CANDIDATE RANKING */}
        <div className="card">
          <div className="card-title">
            <span>Candidate Cause Ranking ({candidates.length})</span>
            {candidates.length > 5 && (
              <button type="button" className="btn btn-sm" onClick={() => setShowAllCandidates((v) => !v)}>
                {showAllCandidates ? 'Show Top 5' : `View All Candidates (${candidates.length})`}
              </button>
            )}
          </div>
          <div className="dim" style={{ fontSize: 11, marginBottom: 8 }}>
            Tied rankings are preserved. Heuristic rank order is not a calibrated probability.
          </div>
          <div className="table-wrap" style={{ maxHeight: 330, overflowY: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Candidate Cause</th>
                  <th>Service</th>
                  <th>Sup</th>
                  <th>Con</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {visibleCandidates.map((c) => {
                  const key = c.candidate_id || c.cause_code;
                  const isOpen = expandedCode === key;
                  const supList = c.supporting_evidence_json || [];
                  const conList = c.contradicting_evidence_json || [];
                  const misList = c.missing_evidence_json || [];
                  return (
                    <React.Fragment key={key}>
                      <tr onClick={() => setExpandedCode(isOpen ? null : key)} style={{ cursor: 'pointer' }}>
                        <td className="mono">
                          {isOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />} #{c.rank_position}
                        </td>
                        <td style={{ fontWeight: 600 }}>{friendlyCause(c.cause_category)}</td>
                        <td className="mono">{c.service_name || '—'}</td>
                        <td className="mono" style={{ color: '#22c55e' }}>{supList.length}</td>
                        <td className="mono" style={{ color: '#ef4444' }}>{conList.length}</td>
                        <td>
                          {c.is_tied && <Badge value="TIED" />}
                          {!c.is_tied && c.is_dependency_only && <span className="dim" style={{ fontSize: 11 }}>DEP-ONLY</span>}
                          {!c.is_tied && !c.is_dependency_only && <Badge value={c.causal_status || 'CORRELATED'} />}
                        </td>
                      </tr>
                      {isOpen && (
                        <tr>
                          <td colSpan={6} style={{ background: 'rgba(15,23,42,0.65)', padding: 10, fontSize: 12 }}>
                            <div className="muted" style={{ marginBottom: 6 }}>{c.description}</div>
                            <div><strong style={{ color: '#22c55e' }}>Supporting ({supList.length}):</strong> {supList.slice(0, 2).map((x) => x.explanation || x.rule_id).join('; ') || 'None'}</div>
                            <div><strong style={{ color: '#ef4444' }}>Contradicting ({conList.length}):</strong> {conList.slice(0, 2).map((x) => x.explanation || x.rule_id).join('; ') || 'None'}</div>
                            <div><strong style={{ color: '#f59e0b' }}>Missing ({misList.length}):</strong> {misList.slice(0, 2).map((x) => x.explanation || x.rule_id).join('; ') || 'None'}</div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
                {visibleCandidates.length === 0 && (
                  <tr><td colSpan={6} className="empty">Analysis not started — run RCA to generate ranked candidates.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* SECTION 5 — AFFECTED SERVICE DEPENDENCY MAP */}
        <div className="card">
          <div className="card-title"><span>Affected Service Dependency Map</span></div>
          <FocusedDependencyMap
            graph={context?.dependency_graph}
            primaryService={incident?.service_name}
            suspectedServices={context?.suspected_services || []}
            liveHealth={liveHealth}
            onSelectService={onOpenServiceByName}
          />
        </div>
      </div>

      {/* SECTION 6 — COMPACT EVIDENCE SUMMARY */}
      <div className="card mt">
        <div className="card-title">
          <span>Evidence Summary (Top {compactEvidence.length} of {collectedTotal})</span>
          <button
            type="button"
            className="btn btn-sm"
            disabled={!selectedIncidentId}
            onClick={() => onOpenEvidence
              ? onOpenEvidence(selectedIncidentId, analysis?.analysis_id, topCandidate?.candidate_id)
              : (onNavigate && onNavigate('evidence', selectedIncidentId))}
          >
            <FileSearch size={12} /> View All Evidence
          </button>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Source</th><th>Observation</th><th>Observed At</th><th>Classification</th></tr>
            </thead>
            <tbody>
              {compactEvidence.map((e) => (
                <tr key={e.evidence_id}>
                  <td><Badge value={e.source_type} /></td>
                  <td>{e.summary_redacted}</td>
                  <td className="dim mono">{fmtTime(e.observed_at)}</td>
                  <td><Badge value={e.stance || 'NEUTRAL'} /></td>
                </tr>
              ))}
              {compactEvidence.length === 0 && (
                <tr><td colSpan={4} className="empty">No supporting or contradicting observations collected yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION 7 — INVESTIGATION ACTIONS & ON-DEMAND VERSION SELECTOR */}
      <div className="card mt">
        <div className="card-title">
          <span>Investigation Actions</span>
          <button type="button" className="btn btn-sm" disabled={history.length === 0} onClick={() => setShowHistory((v) => !v)}>
            <History size={12} /> Analysis Versions ({context?.history_total ?? history.length})
          </button>
        </div>
        <div className="row" style={{ gap: 10, flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={!canAnalyze || !selectedIncidentId || busyAction === 'analyze'}
            title={!canAnalyze ? 'Requires OPERATOR role or higher' : 'Execute authorized RCA'}
            onClick={() => onRunAnalysis && selectedIncidentId && onRunAnalysis(selectedIncidentId)}
          >
            <Play size={12} /> {busyAction === 'analyze' ? 'Analyzing...' : 'Run Analysis'}
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={!selectedIncidentId}
            onClick={() => onOpenEvidence
              ? onOpenEvidence(selectedIncidentId, analysis?.analysis_id, topCandidate?.candidate_id)
              : (onNavigate && onNavigate('evidence', selectedIncidentId))}
          >
            <FileSearch size={12} /> View Evidence
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={!selectedIncidentId}
            onClick={() => onNavigate && onNavigate('diagnostics', selectedIncidentId)}
          >
            <Zap size={12} /> Active Diagnostics
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={!selectedIncidentId || recommendations.length === 0}
            title={recommendations.length === 0 ? 'No recommendations recorded for this incident yet' : 'View SIMULATION_ONLY recovery recommendations'}
            onClick={() => onNavigate && onNavigate('recommendations', selectedIncidentId)}
          >
            <Wrench size={12} /> View Recommendations ({recommendations.length})
          </button>
        </div>

        {showHistory && history.length > 0 && (
          <div className="row mt" style={{ gap: 8, flexWrap: 'wrap', paddingTop: 10, borderTop: '1px solid rgba(148,163,184,0.16)' }}>
            <span className="dim" style={{ fontSize: 12 }}>Select saved version:</span>
            <select
              aria-label="Analysis version"
              value={analysis?.analysis_id || ''}
              onChange={(e) => e.target.value && onSelectVersion && onSelectVersion(e.target.value)}
            >
              {history.map((h) => (
                <option key={h.analysis_id} value={h.analysis_id}>
                  iter #{h.iteration_no} — {h.analysis_status} ({fmtTime(h.created_at)})
                </option>
              ))}
            </select>
            <span className="dim" style={{ fontSize: 11 }}>Historical runs are read-only and never overwritten.</span>
          </div>
        )}
      </div>
    </div>
  );
}
