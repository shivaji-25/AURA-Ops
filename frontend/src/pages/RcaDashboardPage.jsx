import React, { useMemo, useState } from 'react';
import {
  Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import {
  Download, ExternalLink, FileSearch, GitBranch, Play, RefreshCw, ShieldCheck, Wrench, Zap,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

const NODE_POS = {
  frontend: { x: 90, y: 150 },
  'api-gateway': { x: 250, y: 150 },
  'auth-service': { x: 430, y: 55 },
  'catalog-service': { x: 430, y: 120 },
  'booking-service': { x: 430, y: 195 },
  'payment-service': { x: 430, y: 265 },
  'admin-service': { x: 610, y: 80 },
  'notification-service': { x: 610, y: 225 },
  'mysql-db': { x: 760, y: 155 },
};

function nodeColor(name, { primaryService, suspectedSet, liveMap, selectedNode }) {
  if (selectedNode === name) return '#3b82f6';
  const live = liveMap[name];
  if (live === 'DOWN') return '#ef4444';
  if (name === primaryService && live === 'DEGRADED') return '#f97316';
  if (suspectedSet.has(name)) return '#eab308';
  if (live === 'UP') return '#22c55e';
  if (live === 'DEGRADED') return '#f97316';
  return '#64748b';
}

function RcaDependencyGraph({ graph, primaryService, suspectedServices = [], liveHealth, onSelectService }) {
  const [selectedNode, setSelectedNode] = useState(null);
  const [zoom, setZoom] = useState(1);

  const liveMap = useMemo(() => {
    const m = {};
    (liveHealth?.items || []).forEach((item) => {
      m[item.service_name || item.name] = item.health_status;
    });
    return m;
  }, [liveHealth]);

  const suspectedSet = useMemo(() => new Set(suspectedServices), [suspectedServices]);
  const nodes = graph?.nodes || [];
  const edges = graph?.edges || [];

  const connected = useMemo(() => {
    if (!selectedNode) return { upstream: [], downstream: [] };
    return {
      upstream: edges.filter((e) => e.target === selectedNode).map((e) => e.source),
      downstream: edges.filter((e) => e.source === selectedNode).map((e) => e.target),
    };
  }, [selectedNode, edges]);

  return (
    <div>
      <div className="row" style={{ justifyContent: 'space-between', marginBottom: 8, flexWrap: 'wrap', gap: 8 }}>
        <div className="row" style={{ gap: 10, fontSize: 11, flexWrap: 'wrap' }}>
          <span><span style={{ color: '#22c55e' }}>●</span> Healthy</span>
          <span><span style={{ color: '#ef4444' }}>●</span> Unavailable</span>
          <span><span style={{ color: '#f97316' }}>●</span> Degraded</span>
          <span><span style={{ color: '#eab308' }}>●</span> Suspected Candidate</span>
          <span><span style={{ color: '#3b82f6' }}>●</span> Selected</span>
          <span><span style={{ color: '#64748b' }}>●</span> Unknown</span>
        </div>
        <div className="row" style={{ gap: 6 }}>
          <button className="btn btn-sm" onClick={() => setZoom((z) => Math.max(0.7, +(z - 0.15).toFixed(2)))}>−</button>
          <span className="mono dim" style={{ fontSize: 11 }}>{Math.round(zoom * 100)}%</span>
          <button className="btn btn-sm" onClick={() => setZoom((z) => Math.min(1.6, +(z + 0.15).toFixed(2)))}>+</button>
          <button className="btn btn-sm" onClick={() => { setZoom(1); setSelectedNode(null); }}>Fit</button>
        </div>
      </div>

      <div style={{ overflow: 'auto', background: '#0b1220', borderRadius: 8, border: '1px solid rgba(148,163,184,0.16)', padding: 8 }}>
        <svg
          width={Math.round(860 * zoom)}
          height={Math.round(320 * zoom)}
          viewBox="0 0 860 320"
          role="img"
          aria-label="Service Dependency Graph for RCA"
        >
          <defs>
            <marker id="rcaArrow" viewBox="0 0 10 10" refX="26" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b" />
            </marker>
          </defs>
          {edges.map((e, i) => {
            const p1 = NODE_POS[e.source];
            const p2 = NODE_POS[e.target];
            if (!p1 || !p2) return null;
            const hl = selectedNode && (e.source === selectedNode || e.target === selectedNode);
            const prop = e.source === primaryService || suspectedSet.has(e.target);
            return (
              <line
                key={`${e.source}-${e.target}-${i}`}
                x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y}
                stroke={hl ? '#38bdf8' : (prop ? '#eab308' : '#475569')}
                strokeWidth={hl ? 2.4 : (prop ? 1.8 : 1.2)}
                strokeOpacity={hl || !selectedNode ? 0.85 : 0.25}
                strokeDasharray={e.relationship_kind === 'RUNTIME_OBSERVED' ? 'none' : '4 3'}
                markerEnd="url(#rcaArrow)"
              />
            );
          })}
          {nodes.map((n) => {
            const pos = NODE_POS[n.name] || { x: 100, y: 100 };
            const fill = nodeColor(n.name, { primaryService, suspectedSet, liveMap, selectedNode });
            const isPrimary = n.name === primaryService;
            return (
              <g
                key={n.name}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelectedNode((cur) => (cur === n.name ? null : n.name))}
              >
                <circle
                  cx={pos.x} cy={pos.y} r={isPrimary ? 21 : 17}
                  fill="#0f172a" stroke={fill} strokeWidth={isPrimary ? 3.5 : 2.5}
                />
                {suspectedSet.has(n.name) && (
                  <circle cx={pos.x} cy={pos.y} r={24} fill="none" stroke="#eab308" strokeDasharray="3 3" strokeWidth={1.5} />
                )}
                <text x={pos.x} y={pos.y + 34} textAnchor="middle" fill="#e2e8f0" fontSize={10.5} fontFamily="monospace">
                  {n.name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {selectedNode && (
        <div className="row mt" style={{ gap: 12, fontSize: 12, flexWrap: 'wrap', justifyContent: 'space-between' }}>
          <div className="row" style={{ gap: 12, flexWrap: 'wrap' }}>
            <strong className="mono">{selectedNode}</strong>
            <Badge value={liveMap[selectedNode] || 'UNKNOWN'} />
            {selectedNode === primaryService && <Badge value="AFFECTED" />}
            {suspectedSet.has(selectedNode) && <span className="dim">Suspected candidate (not confirmed cause)</span>}
            <span className="dim">Upstream: {connected.upstream.join(', ') || 'none'}</span>
            <span className="dim">Downstream: {connected.downstream.join(', ') || 'none'}</span>
          </div>
          {onSelectService && (
            <button className="btn btn-sm" onClick={() => onSelectService(selectedNode)}>View Service</button>
          )}
        </div>
      )}
      <div className="dim mt" style={{ fontSize: 11 }}>
        Nodes: {graph?.node_count ?? nodes.length} · Edges: {graph?.edge_count ?? edges.length} · Cycles: {(graph?.cycles || []).length} · Solid = runtime-observed trace edge, Dashed = static repo config. Proximity alone does NOT prove causation.
      </div>
    </div>
  );
}

export function RcaDashboardPage({
  summary,
  incidents = [],
  incidentsTotal = 0,
  services = [],
  filters,
  onFiltersChange,
  selectedIncidentId,
  onSelectIncident,
  context,
  contextLoading = false,
  liveHealth,
  userRole = 'VIEWER',
  autoRefresh = true,
  backendUnavailable = false,
  lastUpdated = null,
  busyAction = null,
  onToggleAutoRefresh,
  onRefresh,
  onRunAnalysis,
  onCompare,
  compareResult = null,
  onExportReport,
  onNavigate,
  onOpenServiceByName,
}) {
  const [evidenceTab, setEvidenceTab] = useState('SUPPORTING');
  const [showDepOnly, setShowDepOnly] = useState(false);
  const [selectedCandidate, setSelectedCandidate] = useState(null);
  const [compareBase, setCompareBase] = useState('');
  const [compareTarget, setCompareTarget] = useState('');

  const canAnalyze = ['OPERATOR', 'APPROVER', 'ADMIN', 'SYSTEM_AGENT'].includes(String(userRole).toUpperCase());

  const analysis = context?.analysis || null;
  const incident = context?.incident || null;
  const candidates = context?.candidates || [];
  const history = context?.history || [];
  const evidenceItems = context?.evidence_items || [];
  const evidenceCounts = context?.evidence_counts || { SUPPORTING: 0, CONTRADICTING: 0, MISSING: 0, NEUTRAL: 0 };
  const diag = context?.diagnostic_summary || null;
  const invariants = context?.invariant_evaluations || [];
  const recommendations = context?.recommendations || [];
  const explanation = analysis?.explanation_json || {};
  const claims = explanation?.claims || {};
  const timings = analysis?.timings_json || {};

  const visibleCandidates = useMemo(
    () => (showDepOnly ? candidates : candidates.filter((c) => !c.is_dependency_only || c.rank_position <= 5)),
    [candidates, showDepOnly],
  );

  const filteredEvidence = useMemo(
    () => evidenceItems.filter((e) => (e.stance || 'NEUTRAL').toUpperCase() === evidenceTab),
    [evidenceItems, evidenceTab],
  );

  const topScoreChart = useMemo(
    () => visibleCandidates.slice(0, 8).map((c) => ({
      name: `${c.cause_category.slice(0, 14)}:${(c.service_name || '').split('-')[0]}`,
      score: Number(c.raw_score ?? 0),
      tied: Boolean(c.is_tied),
      depOnly: Boolean(c.is_dependency_only),
    })),
    [visibleCandidates],
  );

  const totalPages = Math.max(1, Math.ceil(incidentsTotal / (filters.limit || 20)));
  const currentPage = Math.floor((filters.offset || 0) / (filters.limit || 20)) + 1;

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err">
          AURA-Ops backend is temporarily unreachable. Showing last cached RCA state.
        </div>
      )}

      {/* SECTION A — HEADER */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <GitBranch size={18} />
              <strong style={{ fontSize: 16 }}>Root-Cause Analysis</strong>
              <Badge value={context?.diagnosis_status || 'UNANALYZED'} />
              {analysis && <Badge value={analysis.analysis_status} />}
              <span className="sim-pill">SIMULATION_ONLY</span>
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Incident: <strong className="mono">{incident ? `${incident.incident_key} (#${incident.incident_id})` : (selectedIncidentId ? `#${selectedIncidentId}` : 'None')}</strong>
              {' · '}Affected Service: <strong className="mono">{incident?.service_name || '—'}</strong>
              {' · '}Ranker: <span className="mono">{analysis?.ranking_version || '—'}</span>
              {' · '}Last Run: <span className="mono">{analysis ? fmtTime(analysis.created_at) : 'Not analyzed'}</span>
              {' · '}Updated: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
            </div>
          </div>
          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <label className="row dim" style={{ gap: 4, fontSize: 12, cursor: 'pointer' }}>
              <input type="checkbox" checked={autoRefresh} onChange={onToggleAutoRefresh} />
              Auto-refresh
            </label>
            <button className="btn btn-sm" onClick={onRefresh}><RefreshCw size={12} /> Refresh</button>
            {canAnalyze && selectedIncidentId && (
              <button
                className="btn btn-primary btn-sm"
                disabled={busyAction === 'analyze'}
                onClick={() => onRunAnalysis && onRunAnalysis(selectedIncidentId)}
              >
                <Play size={12} /> {busyAction === 'analyze' ? 'Analyzing...' : 'Run Analysis'}
              </button>
            )}
            {selectedIncidentId && (
              <button className="btn btn-sm" onClick={() => onNavigate && onNavigate('evidence', selectedIncidentId)}>
                <FileSearch size={12} /> View Evidence
              </button>
            )}
            {selectedIncidentId && (
              <button className="btn btn-sm" onClick={() => onNavigate && onNavigate('diagnostics', selectedIncidentId)}>
                <Zap size={12} /> Open Diagnostics
              </button>
            )}
            {analysis && onExportReport && (
              <>
                <button className="btn btn-sm" onClick={() => onExportReport(analysis.analysis_id, 'json')}>
                  <Download size={12} /> Export JSON
                </button>
                <button className="btn btn-sm" onClick={() => onExportReport(analysis.analysis_id, 'csv')}>
                  <Download size={12} /> Export CSV
                </button>
              </>
            )}
            {context?.grafana_url && (
              <a className="btn btn-sm" href={context.grafana_url} target="_blank" rel="noreferrer">
                <ExternalLink size={12} /> Grafana
              </a>
            )}
          </div>
        </div>
      </div>

      {/* SECTION B — SUMMARY KPI CARDS */}
      <div className="grid grid-4 mt">
        <div className="card"><div className="card-title">Total RCA Analyses</div><div className="kpi-val">{summary?.total_analyses ?? '—'}</div><div className="dim" style={{ fontSize: 11 }}>All persisted runs</div></div>
        <div className="card"><div className="card-title">Incidents Analyzed</div><div className="kpi-val">{summary?.incidents_analyzed ?? '—'}</div><div className="dim" style={{ fontSize: 11 }}>Distinct incidents</div></div>
        <div className="card"><div className="card-title">Completed Analyses</div><div className="kpi-val" style={{ color: '#22c55e' }}>{summary?.completed_analyses ?? '—'}</div><div className="dim" style={{ fontSize: 11 }}>Supporting evidence found</div></div>
        <div className="card"><div className="card-title">Inconclusive / Insufficient</div><div className="kpi-val" style={{ color: '#f59e0b' }}>{summary?.inconclusive_analyses ?? '—'}</div><div className="dim" style={{ fontSize: 11 }}>Need more evidence</div></div>
        <div className="card"><div className="card-title">Avg Processing Time</div><div className="kpi-val">{summary?.avg_duration_ms != null ? `${(summary.avg_duration_ms / 1000).toFixed(2)}s` : 'N/A'}</div><div className="dim" style={{ fontSize: 11 }}>Measured wall-clock</div></div>
        <div className="card"><div className="card-title">Candidates Identified</div><div className="kpi-val">{summary?.total_candidates ?? '—'}</div><div className="dim" style={{ fontSize: 11 }}>{summary?.tied_candidates ?? 0} tied across runs</div></div>
        <div className="card"><div className="card-title">Available Evidence</div><div className="kpi-val">{summary?.available_evidence_count ?? '—'}</div><div className="dim" style={{ fontSize: 11 }}>Persisted references</div></div>
        <div className="card"><div className="card-title">Active Incident Duration</div><div className="kpi-val">{timings?.total_ms != null ? `${(timings.total_ms / 1000).toFixed(2)}s` : 'N/A'}</div><div className="dim" style={{ fontSize: 11 }}>Selected run</div></div>
      </div>

      {/* SECTION C — INCIDENT SELECTION */}
      <div className="card mt">
        <div className="card-title">
          <span>Incident Selector ({incidentsTotal} total)</span>
          <span className="dim" style={{ fontSize: 11 }}>Selecting an incident updates all panels below</span>
        </div>
        <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
          <input
            type="text"
            placeholder="Search ID, key, title..."
            value={filters.q || ''}
            onChange={(e) => onFiltersChange({ ...filters, q: e.target.value, offset: 0 })}
            style={{ padding: '5px 8px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0' }}
          />
          <select value={filters.service_id || ''} onChange={(e) => onFiltersChange({ ...filters, service_id: e.target.value, offset: 0 })}>
            <option value="">All Services</option>
            {services.map((s) => <option key={s.service_id} value={s.service_id}>{s.name}</option>)}
          </select>
          <select value={filters.severity || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, severity: e.target.value, offset: 0 })}>
            <option value="ALL">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select value={filters.status || 'ALL'} onChange={(e) => onFiltersChange({ ...filters, status: e.target.value, offset: 0 })}>
            <option value="ALL">All Statuses</option>
            <option value="OPEN">OPEN</option>
            <option value="INVESTIGATING">INVESTIGATING</option>
            <option value="RESOLVED">RESOLVED</option>
            <option value="CLOSED">CLOSED</option>
          </select>
        </div>

        <div className="table-wrap" style={{ maxHeight: 240, overflowY: 'auto' }}>
          <table>
            <thead>
              <tr><th>ID</th><th>Title</th><th>Service</th><th>Severity</th><th>Status</th><th>Detected</th><th>Anomalies</th><th>Evidence</th><th>RCA Status</th></tr>
            </thead>
            <tbody>
              {incidents.map((inc) => (
                <tr
                  key={inc.incident_id}
                  onClick={() => onSelectIncident(inc.incident_id)}
                  style={{
                    cursor: 'pointer',
                    background: Number(selectedIncidentId) === Number(inc.incident_id) ? 'rgba(56,189,248,0.12)' : undefined,
                  }}
                >
                  <td className="mono">#{inc.incident_id}</td>
                  <td>{inc.title}</td>
                  <td className="mono">{inc.service_name || '—'}</td>
                  <td><Badge value={inc.severity} /></td>
                  <td><Badge value={inc.status} /></td>
                  <td className="dim">{fmtTime(inc.started_at)}</td>
                  <td className="mono">{inc.anomaly_count}</td>
                  <td className="mono">{inc.evidence_count}</td>
                  <td><Badge value={inc.latest_analysis_status} /></td>
                </tr>
              ))}
              {incidents.length === 0 && <tr><td colSpan={9} className="empty">No matching incidents found.</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="row mt" style={{ justifyContent: 'space-between', fontSize: 12 }}>
          <span className="dim">Page {currentPage} / {totalPages}</span>
          <div className="row" style={{ gap: 6 }}>
            <button className="btn btn-sm" disabled={currentPage <= 1} onClick={() => onFiltersChange({ ...filters, offset: Math.max(0, (filters.offset || 0) - (filters.limit || 20)) })}>Prev</button>
            <button className="btn btn-sm" disabled={currentPage >= totalPages} onClick={() => onFiltersChange({ ...filters, offset: (filters.offset || 0) + (filters.limit || 20) })}>Next</button>
          </div>
        </div>
      </div>

      {contextLoading && <div className="banner-info mt">Loading investigation context for Incident #{selectedIncidentId}...</div>}

      {/* SECTION D — ROOT-CAUSE CANDIDATE RANKING */}
      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title">
            <span>Root-Cause Candidate Ranking ({candidates.length})</span>
            <label className="row dim" style={{ gap: 4, fontSize: 11, cursor: 'pointer' }}>
              <input type="checkbox" checked={showDepOnly} onChange={(e) => setShowDepOnly(e.target.checked)} />
              Show all dep-only
            </label>
          </div>
          <div className="dim" style={{ fontSize: 11, marginBottom: 8 }}>
            Scores are <strong>HEURISTIC_SCORE</strong> weights (NOT calibrated probabilities). Probability displays <strong>N/A</strong> unless empirically calibrated.
          </div>
          <div className="table-wrap" style={{ maxHeight: 340, overflowY: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Rank</th><th>Category</th><th>Service</th><th>Score</th><th>Belief / Prob</th>
                  <th>Sup</th><th>Con</th><th>Mis</th><th>Flags</th>
                </tr>
              </thead>
              <tbody>
                {visibleCandidates.map((c) => (
                  <tr
                    key={c.candidate_id || `${c.rank_position}-${c.cause_code}`}
                    onClick={() => setSelectedCandidate(c)}
                    style={{ cursor: 'pointer', background: selectedCandidate?.cause_code === c.cause_code ? 'rgba(56,189,248,0.1)' : undefined }}
                  >
                    <td className="mono">#{c.rank_position}</td>
                    <td className="mono" style={{ fontWeight: 600 }}>{c.cause_category}</td>
                    <td className="mono">{c.service_name || c.service_id || '—'}</td>
                    <td className="mono">{Number(c.raw_score ?? 0).toFixed(4)}</td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {c.probability != null ? `${(Number(c.probability) * 100).toFixed(1)}% (${c.belief_provenance})` : `N/A (${c.belief_provenance || 'HEURISTIC_SCORE'})`}
                    </td>
                    <td className="mono" style={{ color: '#22c55e' }}>{(c.supporting_evidence_json || []).length}</td>
                    <td className="mono" style={{ color: '#ef4444' }}>{(c.contradicting_evidence_json || []).length}</td>
                    <td className="mono" style={{ color: '#f59e0b' }}>{(c.missing_evidence_json || []).length}</td>
                    <td style={{ fontSize: 10 }}>
                      {c.is_tied && <Badge value="TIED" />}
                      {c.is_dependency_only && <span className="dim"> DEP-ONLY</span>}
                    </td>
                  </tr>
                ))}
                {visibleCandidates.length === 0 && <tr><td colSpan={9} className="empty">No RCA analysis yet — click Run Analysis (OPERATOR+) or select an analyzed incident.</td></tr>}
              </tbody>
            </table>
          </div>
          {selectedCandidate && (
            <div className="mt" style={{ padding: 10, background: 'rgba(15,23,42,0.7)', borderRadius: 6, border: '1px solid rgba(148,163,184,0.2)', fontSize: 12 }}>
              <div className="row" style={{ justifyContent: 'space-between' }}>
                <strong className="mono">{selectedCandidate.cause_code}</strong>
                <button className="btn btn-sm" onClick={() => setSelectedCandidate(null)}>Close</button>
              </div>
              <div className="muted mt">{selectedCandidate.description}</div>
              <div className="dim mt">Hop distance: {selectedCandidate.hop_distance ?? '—'} · Evidence coverage: {Number(selectedCandidate.evidence_coverage ?? 0).toFixed(2)} · Causal status: {selectedCandidate.causal_status}</div>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-title"><span>Top Candidate Heuristic Scores (Not Probabilities)</span></div>
          {topScoreChart.length > 0 ? (
            <div style={{ width: '100%', height: 280 }}>
              <ResponsiveContainer>
                <BarChart data={topScoreChart} layout="vertical" margin={{ left: 10, right: 20 }}>
                  <CartesianGrid stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
                  <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                  <YAxis type="category" dataKey="name" width={145} stroke="#94a3b8" fontSize={10} />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                  <Bar dataKey="score" name="Heuristic Score">
                    {topScoreChart.map((entry, idx) => (
                      <Cell key={idx} fill={entry.depOnly ? '#64748b' : (entry.tied ? '#eab308' : '#38bdf8')} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="empty">Run or select an analyzed incident to compare heuristic scores.</div>
          )}
        </div>
      </div>

      {/* SECTION E — INTERACTIVE SERVICE DEPENDENCY GRAPH */}
      <div className="card mt">
        <div className="card-title"><span>Service Dependency Graph & Propagation Context</span></div>
        <RcaDependencyGraph
          graph={context?.dependency_graph}
          primaryService={incident?.service_name}
          suspectedServices={context?.suspected_services || []}
          liveHealth={liveHealth}
          onSelectService={onOpenServiceByName}
        />
      </div>

      {/* SECTION F & G — EVIDENCE BREAKDOWN & UNCERTAINTY PANEL */}
      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title">
            <span>Evidence Breakdown</span>
            {selectedIncidentId && (
              <button className="btn btn-sm" onClick={() => onNavigate && onNavigate('evidence', selectedIncidentId)}>
                <FileSearch size={12} /> Evidence Explorer
              </button>
            )}
          </div>
          <div className="row" style={{ gap: 6, marginBottom: 10, flexWrap: 'wrap' }}>
            {['SUPPORTING', 'CONTRADICTING', 'MISSING', 'NEUTRAL'].map((tab) => (
              <button
                key={tab}
                className={`btn btn-sm ${evidenceTab === tab ? 'btn-primary' : ''}`}
                onClick={() => setEvidenceTab(tab)}
              >
                {tab} ({evidenceCounts[tab] || 0})
              </button>
            ))}
          </div>
          <div className="table-wrap" style={{ maxHeight: 260, overflowY: 'auto' }}>
            <table>
              <thead><tr><th>ID</th><th>Source</th><th>Service</th><th>Metric/Ref</th><th>Summary</th><th>Observed</th></tr></thead>
              <tbody>
                {filteredEvidence.map((e) => (
                  <tr key={e.evidence_id}>
                    <td className="mono">#{e.evidence_id}</td>
                    <td><Badge value={e.source_type} /></td>
                    <td className="mono">{e.service_name || '—'}</td>
                    <td className="mono" style={{ fontSize: 11 }}>{e.metric_name || e.trace_id?.slice(0, 10) || '—'}</td>
                    <td>{e.summary_redacted}</td>
                    <td className="dim">{fmtTime(e.observed_at)}</td>
                  </tr>
                ))}
                {filteredEvidence.length === 0 && <tr><td colSpan={6} className="empty">No {evidenceTab.toLowerCase()} evidence recorded for this incident.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-title">
            <span>Diagnostic Uncertainty (Active Observability)</span>
            {selectedIncidentId && (
              <button className="btn btn-sm" onClick={() => onNavigate && onNavigate('diagnostics', selectedIncidentId)}>
                <Zap size={12} /> Active Diagnostics
              </button>
            )}
          </div>
          {diag ? (
            <div style={{ fontSize: 13 }}>
              <div className="grid grid-2" style={{ gap: 10 }}>
                <div><span className="dim">Session:</span> <strong className="mono">{diag.session_id}</strong></div>
                <div><span className="dim">Provenance:</span> <Badge value={diag.belief_provenance} /></div>
                <div><span className="dim">Initial Entropy:</span> <strong className="mono">{diag.initial_entropy_bits.toFixed(4)} bits</strong></div>
                <div><span className="dim">Current/Final Entropy:</span> <strong className="mono">{diag.final_entropy_bits.toFixed(4)} bits</strong></div>
                <div><span className="dim">Uncertainty Reduction:</span> <strong className="mono" style={{ color: '#22c55e' }}>{diag.entropy_reduction_bits.toFixed(4)} bits</strong></div>
                <div><span className="dim">Probes Executed:</span> <strong className="mono">{diag.probes_executed}</strong> (cost {diag.total_cost.toFixed(2)})</div>
                <div><span className="dim">Stopping Reason:</span> <Badge value={diag.stopping_reason || 'NONE'} /></div>
              </div>
              {(diag.probes || []).length > 0 && (
                <div className="table-wrap mt">
                  <table>
                    <thead><tr><th>#</th><th>Probe</th><th>Outcome</th><th>IG (bits)</th><th>H After</th><th>Cost</th></tr></thead>
                    <tbody>
                      {diag.probes.map((p) => (
                        <tr key={p.execution_id}>
                          <td className="mono">{p.step_no}</td>
                          <td className="mono">{p.probe_code}</td>
                          <td><Badge value={p.outcome_label} /></td>
                          <td className="mono">{p.expected_ig_bits != null ? p.expected_ig_bits.toFixed(4) : 'N/A'}</td>
                          <td className="mono">{p.observed_entropy_after_bits.toFixed(4)}</td>
                          <td className="mono">{p.estimated_cost.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ) : (
            <div className="empty">No diagnostic session executed yet for this incident. Entropy &amp; probe cost unavailable.</div>
          )}
        </div>
      </div>

      {/* SECTION H — STRUCTURED EXPLANATION, INVARIANTS & RECOMMENDATIONS */}
      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title"><span>Structured Evidence-Backed Explanation</span></div>
          {analysis ? (
            <div style={{ fontSize: 12.5, lineHeight: 1.55 }}>
              <strong>Observed Facts</strong>
              <ul>{(claims.OBSERVED_FACT || []).slice(0, 6).map((f, i) => <li key={i}>{f}</li>)}</ul>
              <strong className="mt">Correlated Observations</strong>
              <ul>{(claims.CORRELATION || []).slice(0, 5).map((c, i) => <li key={i}>{c}</li>)}{(claims.CORRELATION || []).length === 0 && <li className="dim">None recorded.</li>}</ul>
              <strong className="mt">Candidate Hypotheses (NOT proven causation)</strong>
              <ul>{(claims.HYPOTHESIS || []).slice(0, 5).map((h, i) => <li key={i}>{h}</li>)}</ul>
              <strong className="mt">Limitations &amp; Uncertainty</strong>
              <ul>{(explanation.limitations || []).map((l, i) => <li key={i} className="dim">{l}</li>)}</ul>
            </div>
          ) : (
            <div className="empty">No structured explanation available yet.</div>
          )}
        </div>

        <div className="card">
          <div className="card-title">
            <span>Behavioral Invariants &amp; Recovery Suggestions</span>
            <div className="row" style={{ gap: 6 }}>
              <button className="btn btn-sm" onClick={() => onNavigate && onNavigate('invariants', selectedIncidentId)}><ShieldCheck size={12} /> Invariants</button>
              <button className="btn btn-sm" onClick={() => onNavigate && onNavigate('recommendations', selectedIncidentId)}><Wrench size={12} /> Recommendations</button>
            </div>
          </div>
          <strong style={{ fontSize: 12 }}>Behavioral Validation ({invariants.length})</strong>
          <div className="table-wrap" style={{ maxHeight: 130, overflowY: 'auto', marginBottom: 10 }}>
            <table>
              <thead><tr><th>Invariant</th><th>Service</th><th>Status</th><th>Summary</th></tr></thead>
              <tbody>
                {invariants.map((inv) => (
                  <tr key={inv.evaluation_id}>
                    <td className="mono">{inv.invariant_code}</td>
                    <td className="mono">{inv.service_name}</td>
                    <td><Badge value={inv.status} /></td>
                    <td style={{ fontSize: 11 }}>{inv.observed_summary}</td>
                  </tr>
                ))}
                {invariants.length === 0 && <tr><td colSpan={4} className="empty">No invariant evaluations linked to this incident.</td></tr>}
              </tbody>
            </table>
          </div>
          <strong style={{ fontSize: 12 }}>Recommendations ({recommendations.length}, SIMULATION_ONLY)</strong>
          <div className="table-wrap" style={{ maxHeight: 130, overflowY: 'auto' }}>
            <table>
              <thead><tr><th>Action</th><th>Target</th><th>Risk</th><th>Policy</th></tr></thead>
              <tbody>
                {recommendations.map((r) => (
                  <tr key={r.action_id}>
                    <td className="mono">{r.action_code}</td>
                    <td className="mono">{r.target_service}</td>
                    <td><Badge value={r.risk_level} /></td>
                    <td><Badge value={r.policy_decision} /></td>
                  </tr>
                ))}
                {recommendations.length === 0 && <tr><td colSpan={4} className="empty">No recovery recommendations recorded for this incident.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* SECTION I — ANALYSIS HISTORY & COMPARISON */}
      <div className="card mt">
        <div className="card-title">
          <span>Analysis History &amp; Side-by-Side Comparison ({context?.history_total ?? history.length} runs)</span>
          {history.length >= 2 && onCompare && (
            <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
              <select value={compareBase} onChange={(e) => setCompareBase(e.target.value)}>
                <option value="">Base run...</option>
                {history.map((h) => <option key={h.analysis_id} value={h.analysis_id}>iter #{h.iteration_no} ({h.analysis_id})</option>)}
              </select>
              <select value={compareTarget} onChange={(e) => setCompareTarget(e.target.value)}>
                <option value="">Target run...</option>
                {history.map((h) => <option key={h.analysis_id} value={h.analysis_id}>iter #{h.iteration_no} ({h.analysis_id})</option>)}
              </select>
              <button
                className="btn btn-sm btn-primary"
                disabled={!compareBase || !compareTarget || compareBase === compareTarget}
                onClick={() => onCompare(compareBase, compareTarget)}
              >
                Compare Analysis
              </button>
            </div>
          )}
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Analysis ID</th><th>Iter</th><th>Status</th><th>Ranker</th><th>Duration</th><th>Created By</th><th>Timestamp</th><th>Export</th></tr></thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.analysis_id}>
                  <td className="mono">{h.analysis_id}</td>
                  <td className="mono">#{h.iteration_no}</td>
                  <td><Badge value={h.analysis_status} /></td>
                  <td className="mono">{h.ranking_version}</td>
                  <td className="mono">{h.timings_json?.total_ms != null ? `${(Number(h.timings_json.total_ms) / 1000).toFixed(2)}s` : '—'}</td>
                  <td className="mono">{h.created_by}</td>
                  <td className="dim">{fmtTime(h.created_at)}</td>
                  <td>
                    {onExportReport && (
                      <button className="btn btn-sm" onClick={() => onExportReport(h.analysis_id, 'json')}>JSON</button>
                    )}
                  </td>
                </tr>
              ))}
              {history.length === 0 && <tr><td colSpan={8} className="empty">No historical RCA runs for this incident.</td></tr>}
            </tbody>
          </table>
        </div>

        {compareResult?.diffs && (
          <div className="mt">
            <strong style={{ fontSize: 12 }}>
              Comparison: {compareResult.base?.analysis_id} (iter #{compareResult.base?.iteration_no}) → {compareResult.target?.analysis_id} (iter #{compareResult.target?.iteration_no})
            </strong>
            <div className="table-wrap mt">
              <table>
                <thead><tr><th>Cause Code</th><th>Change</th><th>Base Rank</th><th>Target Rank</th><th>Base Score</th><th>Target Score</th><th>Δ Score</th></tr></thead>
                <tbody>
                  {compareResult.diffs.slice(0, 15).map((d) => (
                    <tr key={d.cause_code}>
                      <td className="mono">{d.cause_code}</td>
                      <td><Badge value={d.change} /></td>
                      <td className="mono">{d.base_rank ?? '—'}</td>
                      <td className="mono">{d.target_rank ?? '—'}</td>
                      <td className="mono">{d.base_score != null ? d.base_score.toFixed(4) : '—'}</td>
                      <td className="mono">{d.target_score != null ? d.target_score.toFixed(4) : '—'}</td>
                      <td className="mono">{d.score_delta != null ? d.score_delta.toFixed(4) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
