import React, { useMemo, useState } from 'react';
import {
  ArrowUpDown, CheckSquare, FileSearch, GitBranch, Play, RefreshCw, Search, Wrench, X, Zap,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

function friendlyAction(code) {
  return String(code || 'Action').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function friendlyCause(cat) {
  if (!cat) return 'Unknown';
  return String(cat).replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function RecommendationsSimplifiedPage({
  recommendations = [],
  approvals = [],
  actions = [],
  incidents = [],
  selectedIncidentId = null,
  onSelectIncident,
  incidentContext = null,
  operationalOnly = true,
  onToggleOperationalOnly,
  userRole = 'VIEWER',
  busyGenerate = false,
  busyActionKey = null,
  backendUnavailable = false,
  lastUpdated = null,
  onRefresh,
  onGenerateRecommendation,
  onSimulate,
  onNavigate,
}) {
  const [searchText, setSearchText] = useState('');
  const [serviceFilter, setServiceFilter] = useState('ALL');
  const [riskFilter, setRiskFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);
  const [detailRec, setDetailRec] = useState(null);
  const pageSize = 15;

  const canGenerate = ['OPERATOR', 'ADMIN', 'SYSTEM_AGENT'].includes(String(userRole).toUpperCase());

  const actionMetaByCode = useMemo(() => {
    const m = {};
    actions.forEach((a) => { m[a.action_code] = a; });
    return m;
  }, [actions]);

  const approvalByActionId = useMemo(() => {
    const m = {};
    approvals.forEach((a) => {
      if (!m[a.action_id]) m[a.action_id] = a;
    });
    return m;
  }, [approvals]);

  const pendingActionIds = useMemo(() => {
    const s = new Set();
    approvals.forEach((a) => {
      if (a.status === 'PENDING') s.add(a.action_id);
    });
    return s;
  }, [approvals]);

  const services = useMemo(
    () => Array.from(new Set(recommendations.map((r) => r.target_service_name).filter(Boolean))).sort(),
    [recommendations],
  );

  // Full-dataset KPI counts derived ONLY from persisted recommendations (never action definitions)
  const kpis = useMemo(() => {
    let low = 0;
    let medium = 0;
    let highCrit = 0;
    recommendations.forEach((r) => {
      const rl = String(r.risk_level || '').toUpperCase();
      if (rl === 'LOW') low += 1;
      else if (rl === 'MEDIUM') medium += 1;
      else if (rl === 'HIGH' || rl === 'CRITICAL') highCrit += 1;
    });
    const pending = approvals.filter((a) => a.status === 'PENDING').length;
    return { total: recommendations.length, low, medium, highCrit, pending };
  }, [recommendations, approvals]);

  const filtered = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    const rows = recommendations.filter((r) => {
      if (serviceFilter !== 'ALL' && r.target_service_name !== serviceFilter) return false;
      if (riskFilter === 'HIGH_CRITICAL') {
        if (!['HIGH', 'CRITICAL'].includes(String(r.risk_level).toUpperCase())) return false;
      } else if (riskFilter !== 'ALL' && String(r.risk_level).toUpperCase() !== riskFilter) return false;
      if (statusFilter === 'PENDING_APPROVAL') {
        if (!pendingActionIds.has(r.action_id)) return false;
      } else if (statusFilter !== 'ALL' && String(r.status).toUpperCase() !== statusFilter) return false;
      if (q && !(
        String(r.action_id).includes(q)
        || String(r.incident_id).includes(q)
        || String(r.action_code || '').toLowerCase().includes(q)
        || String(r.target_service_name || '').toLowerCase().includes(q)
        || String(r.explanation || '').toLowerCase().includes(q)
      )) return false;
      return true;
    });
    rows.sort((a, b) => {
      const va = a[sortBy] ?? '';
      const vb = b[sortBy] ?? '';
      const cmp = String(va).localeCompare(String(vb), undefined, { numeric: true });
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return rows;
  }, [recommendations, pendingActionIds, searchText, serviceFilter, riskFilter, statusFilter, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const pagedRows = filtered.slice((page - 1) * pageSize, page * pageSize);

  const inc = incidentContext?.incident || null;
  const analysis = incidentContext?.analysis || null;
  const topCandidate = incidentContext?.candidates?.[0] || null;
  const selectedRecs = selectedIncidentId
    ? recommendations.filter((r) => Number(r.incident_id) === Number(selectedIncidentId))
    : [];
  const leadRec = selectedRecs[0] || null;
  const leadMeta = leadRec ? actionMetaByCode[leadRec.action_code] : null;
  const affectedNodes = leadRec?.blast_radius_json?.affected_services || leadRec?.blast_radius_json?.nodes || [];

  const toggleSort = (col) => {
    if (sortBy === col) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortBy(col); setSortDir('desc'); }
  };

  const resetFilters = () => {
    setSearchText('');
    setServiceFilter('ALL');
    setRiskFilter('ALL');
    setStatusFilter('ALL');
    setPage(1);
  };

  const handleKpiClick = (kind) => {
    setPage(1);
    if (kind === 'ALL') { setRiskFilter('ALL'); setStatusFilter('ALL'); }
    if (kind === 'LOW') { setRiskFilter('LOW'); setStatusFilter('ALL'); }
    if (kind === 'MEDIUM') { setRiskFilter('MEDIUM'); setStatusFilter('ALL'); }
    if (kind === 'HIGH_CRITICAL') { setRiskFilter('HIGH_CRITICAL'); setStatusFilter('ALL'); }
    if (kind === 'PENDING') { setRiskFilter('ALL'); setStatusFilter('PENDING_APPROVAL'); }
  };

  const detailMeta = detailRec ? actionMetaByCode[detailRec.action_code] : null;
  const detailApproval = detailRec ? approvalByActionId[detailRec.action_id] : null;

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Showing last received recommendations.
        </div>
      )}

      {/* SECTION 1 — HEADER & SEARCHABLE INCIDENT SELECTOR */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <Wrench size={18} />
              <strong style={{ fontSize: 16 }}>Recommendations</strong>
              <span className="sim-pill">SIMULATION_ONLY</span>
              {leadRec && <Badge value={leadRec.status} />}
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Affected Service: <strong className="mono">{inc?.service_name || leadRec?.target_service_name || '—'}</strong>
              {' · '}Updated: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
              {' · '}Strictly advisory &amp; simulated — zero real container restarts.
            </div>
          </div>
          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <select
              aria-label="Select incident"
              value={selectedIncidentId || ''}
              onChange={(e) => onSelectIncident && onSelectIncident(e.target.value ? Number(e.target.value) : null)}
              style={{ maxWidth: 260 }}
            >
              <option value="">All Incidents</option>
              {incidents.map((i) => (
                <option key={i.incident_id} value={i.incident_id}>
                  #{i.incident_id} — {i.title} ({i.service_name || 'unknown'})
                </option>
              ))}
            </select>
            {onToggleOperationalOnly && (
              <label
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer' }}
                title="Include records linked to MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents"
              >
                <input
                  type="checkbox"
                  checked={operationalOnly === false}
                  onChange={onToggleOperationalOnly}
                />
                Include test data
              </label>
            )}
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!canGenerate || !selectedIncidentId || busyGenerate}
              title={!canGenerate ? 'Requires OPERATOR role or higher' : (!selectedIncidentId ? 'Select an incident first' : 'Generate policy-checked SIMULATION_ONLY recommendation')}
              onClick={() => onGenerateRecommendation && selectedIncidentId && onGenerateRecommendation(selectedIncidentId)}
            >
              <Play size={12} /> {busyGenerate ? 'Generating...' : 'Generate Recommendation'}
            </button>
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE CLICKABLE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="rec-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        {[
          { key: 'ALL', label: 'Total Recommendations', value: kpis.total, color: undefined, sub: 'Persisted records' },
          { key: 'LOW', label: 'Low-Risk', value: kpis.low, color: '#22c55e', sub: 'Advisory / minimal impact' },
          { key: 'MEDIUM', label: 'Medium-Risk', value: kpis.medium, color: '#eab308', sub: 'Review before approving' },
          { key: 'HIGH_CRITICAL', label: 'High & Critical Risk', value: kpis.highCrit, color: '#ef4444', sub: 'Strict safety gate' },
          { key: 'PENDING', label: 'Pending Approval', value: kpis.pending, color: '#38bdf8', sub: 'Awaiting Approval Center' },
        ].map((card) => (
          <div
            key={card.key}
            role="button"
            tabIndex={0}
            className="card"
            onClick={() => handleKpiClick(card.key)}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && handleKpiClick(card.key)}
            style={{ cursor: 'pointer' }}
          >
            <div className="card-title">{card.label}</div>
            <div className="kpi-val" style={card.color ? { color: card.color } : undefined}>{card.value}</div>
            <div className="dim" style={{ fontSize: 11 }}>{card.sub}</div>
          </div>
        ))}
      </div>

      {/* SECTION 3 — SELECTED PROBLEM SUMMARY */}
      <div className="card mt">
        <div className="card-title">
          <span>Selected Problem Summary</span>
          {selectedIncidentId && onNavigate && (
            <div className="row" style={{ gap: 6 }}>
              <button type="button" className="btn btn-sm" onClick={() => onNavigate('rca', selectedIncidentId)}><GitBranch size={12} /> Open RCA</button>
              <button type="button" className="btn btn-sm" onClick={() => onNavigate('diagnostics', selectedIncidentId)}><Zap size={12} /> Active Diagnostics</button>
            </div>
          )}
        </div>
        {!selectedIncidentId ? (
          <div className="empty">Select an incident above to inspect its suspected cause and recommended solution.</div>
        ) : !inc ? (
          <div className="dim" style={{ fontSize: 12.5 }}>Loading problem context for Incident #{selectedIncidentId}...</div>
        ) : (
          <div className="grid grid-3" style={{ gap: 10, fontSize: 12.5, lineHeight: 1.55 }}>
            <div><span className="dim">Incident:</span> <strong>#{inc.incident_id} — {inc.title}</strong></div>
            <div><span className="dim">Affected Service:</span> <strong className="mono">{inc.service_name || '—'}</strong></div>
            <div><span className="dim">Severity:</span> <Badge value={inc.severity} /></div>
            <div>
              <span className="dim">Suspected Cause:</span>{' '}
              <strong>
                {!analysis
                  ? 'Root-cause analysis has not been performed.'
                  : (analysis.analysis_status === 'INSUFFICIENT_EVIDENCE' || !topCandidate || topCandidate.cause_category === 'UNKNOWN_CAUSE'
                      ? 'Additional investigation required before recommending corrective action.'
                      : friendlyCause(topCandidate.cause_category))}
              </strong>
            </div>
            <div><span className="dim">Diagnosis Status:</span> <Badge value={incidentContext?.diagnosis_status || 'UNANALYZED'} /></div>
            <div><span className="dim">Recommendation Status:</span> <Badge value={leadRec?.status || 'NONE'} /></div>
          </div>
        )}
      </div>

      {/* SECTION 4 — RECOMMENDED SOLUTION */}
      <div className="card mt">
        <div className="card-title">
          <span>Recommended Solution</span>
          {leadRec && <Badge value={leadRec.execution_mode} />}
        </div>
        {!leadRec ? (
          <div className="empty">
            No safe automated recommendation available. Manual investigation required.
          </div>
        ) : (
          <div style={{ fontSize: 13, lineHeight: 1.6 }}>
            <div className="grid grid-2" style={{ gap: 10, marginBottom: 8 }}>
              <div><span className="dim">Recommended Action:</span> <strong>{friendlyAction(leadRec.action_code)}</strong></div>
              <div><span className="dim">Target Service:</span> <strong className="mono">{leadRec.target_service_name}</strong></div>
              <div><span className="dim">Risk Level:</span> <Badge value={leadRec.risk_level} /></div>
              <div><span className="dim">Approval Requirement:</span> <strong>{leadRec.approval_required ? 'Human Approval Required' : 'Advisory'}</strong></div>
              <div><span className="dim">Reversibility:</span> <span className="mono">{leadMeta?.reversibility || 'UNKNOWN'}</span></div>
              <div><span className="dim">Policy Decision:</span> <Badge value={leadRec.policy_decision} /></div>
            </div>
            <div><strong>Why Recommended:</strong> <span className="muted">{leadRec.explanation}</span></div>
            {affectedNodes.length > 0 && (
              <div className="dim" style={{ fontSize: 12, marginTop: 4 }}>
                Potentially affected services: <span className="mono">{affectedNodes.join(', ')}</span>
              </div>
            )}
            <div className="dim" style={{ fontSize: 11.5, marginTop: 6 }}>
              Execution Mode: <strong>SIMULATION_ONLY</strong>. All approval decisions happen in Approval Center.
            </div>
          </div>
        )}
      </div>

      {/* SECTION 5 — AVAILABLE RECOMMENDATIONS TABLE */}
      <div className="card mt">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search recommendations"
                placeholder="Search ID, incident, action, service..."
                value={searchText}
                onChange={(e) => { setSearchText(e.target.value); setPage(1); }}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', minWidth: 220 }}
              />
            </div>
            <select aria-label="Filter by service" value={serviceFilter} onChange={(e) => { setServiceFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Services</option>
              {services.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select aria-label="Filter by risk" value={riskFilter} onChange={(e) => { setRiskFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Risks</option>
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="CRITICAL">CRITICAL</option>
              <option value="HIGH_CRITICAL">HIGH &amp; CRITICAL</option>
            </select>
            <select aria-label="Filter by status" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Statuses</option>
              <option value="RECOMMENDED">RECOMMENDED</option>
              <option value="PENDING_APPROVAL">PENDING APPROVAL</option>
              <option value="BLOCKED">BLOCKED</option>
              <option value="ESCALATED">ESCALATED</option>
            </select>
            <button type="button" className="btn btn-sm" onClick={resetFilters}>Clear Filters</button>
          </div>
          <span className="dim" style={{ fontSize: 12 }}>{filtered.length} record(s)</span>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('action_id')}>ID <ArrowUpDown size={10} /></th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('incident_id')}>Incident <ArrowUpDown size={10} /></th>
                <th>Affected Service</th>
                <th>Suggested Solution</th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('risk_level')}>Risk <ArrowUpDown size={10} /></th>
                <th>Approval</th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('status')}>Status <ArrowUpDown size={10} /></th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {pagedRows.map((r) => (
                <tr key={r.action_id}>
                  <td className="mono">#{r.action_id}</td>
                  <td className="mono">#{r.incident_id}</td>
                  <td className="mono">{r.target_service_name}</td>
                  <td style={{ fontWeight: 600 }}>{friendlyAction(r.action_code)}</td>
                  <td><Badge value={r.risk_level} /></td>
                  <td style={{ fontSize: 12 }}>{r.approval_required ? 'Required' : 'Advisory'}</td>
                  <td><Badge value={pendingActionIds.has(r.action_id) ? 'PENDING_APPROVAL' : r.status} /></td>
                  <td>
                    <button type="button" className="btn btn-sm" onClick={() => setDetailRec(r)}>View Details</button>
                  </td>
                </tr>
              ))}
              {pagedRows.length === 0 && (
                <tr><td colSpan={8} className="empty">No recommendations match the current filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="row mt" style={{ justifyContent: 'space-between', fontSize: 12 }}>
          <span className="dim">Page {page} / {totalPages}</span>
          <div className="row" style={{ gap: 6 }}>
            <button type="button" className="btn btn-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</button>
            <button type="button" className="btn btn-sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </div>
      </div>

      {/* SECTION 6 — ON-DEMAND INDIVIDUAL RECOMMENDATION DETAILS SIDE DRAWER */}
      {detailRec && (
        <div
          role="dialog"
          aria-label="Recommendation details"
          style={{
            position: 'fixed', top: 0, right: 0, bottom: 0, width: 'min(480px, 100vw)',
            background: '#0b1220', borderLeft: '1px solid rgba(56,189,248,0.45)',
            zIndex: 60, overflowY: 'auto', padding: 18, boxShadow: '-8px 0 32px rgba(0,0,0,0.55)',
          }}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
            <strong style={{ fontSize: 15 }}>Recommendation #{detailRec.action_id}</strong>
            <button type="button" className="btn btn-sm" onClick={() => setDetailRec(null)}><X size={13} /> Close</button>
          </div>
          <div style={{ fontSize: 12.5, lineHeight: 1.6 }}>
            <div className="grid grid-2" style={{ gap: 8, marginBottom: 12 }}>
              <div><span className="dim">Incident:</span> <strong className="mono">#{detailRec.incident_id}</strong></div>
              <div><span className="dim">RCA Analysis:</span> <span className="mono">{detailRec.rca_analysis_id || '—'}</span></div>
              <div><span className="dim">Target Service:</span> <strong className="mono">{detailRec.target_service_name}</strong></div>
              <div><span className="dim">Execution Mode:</span> <Badge value={detailRec.execution_mode} /></div>
              <div><span className="dim">Risk Level:</span> <Badge value={detailRec.risk_level} /></div>
              <div><span className="dim">Reversibility:</span> <span className="mono">{detailMeta?.reversibility || 'UNKNOWN'}</span></div>
              <div><span className="dim">Approval:</span> <strong>{detailRec.approval_required ? 'Required' : 'Advisory'}</strong></div>
              <div><span className="dim">Status:</span> <Badge value={detailRec.status} /></div>
              <div><span className="dim">Created At:</span> <span className="mono">{fmtTime(detailRec.created_at)}</span></div>
              <div><span className="dim">Blast Status:</span> <Badge value={detailRec.blast_radius_status} /></div>
            </div>

            <div className="card" style={{ padding: 10, marginBottom: 10 }}>
              <div className="card-title"><span>Reason &amp; Policy Evaluation</span></div>
              <div style={{ marginBottom: 4 }}>{detailRec.explanation}</div>
              <div className="dim" style={{ fontSize: 12 }}>Policy: {detailRec.policy_decision} ({detailRec.policy_reason})</div>
            </div>

            {(detailRec.required_additional_evidence_json || []).length > 0 && (
              <div className="card" style={{ padding: 10, marginBottom: 10 }}>
                <div className="card-title"><span>Verification / Additional Evidence</span></div>
                <ul style={{ margin: '0 0 0 18px' }}>
                  {detailRec.required_additional_evidence_json.map((ev, i) => <li key={i}>{String(ev)}</li>)}
                </ul>
              </div>
            )}

            {detailApproval && (
              <div className="card" style={{ padding: 10, marginBottom: 12 }}>
                <div className="card-title"><span>Linked Approval Status</span></div>
                <div><Badge value={detailApproval.status} /> <span className="mono dim">({detailApproval.approval_uid})</span></div>
                {detailApproval.decided_by && <div className="dim" style={{ fontSize: 11.5 }}>Decided by: {detailApproval.decided_by}</div>}
              </div>
            )}

            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              {String(userRole).toUpperCase() === 'OPERATOR' && onSimulate && (
                detailRec.policy_decision === 'ALLOWED_FOR_SIMULATION' || detailApproval?.status === 'APPROVED'
              ) && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={Boolean(busyActionKey)}
                  onClick={() => onSimulate(detailRec.action_id)}
                >
                  <Play size={12} /> {busyActionKey === `sim:${detailRec.action_id}` ? 'Simulating...' : 'Simulate Recovery (SIMULATION_ONLY)'}
                </button>
              )}
              {onNavigate && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('rca', detailRec.incident_id)}>
                    <GitBranch size={12} /> View Root Cause
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('evidence', detailRec.incident_id)}>
                    <FileSearch size={12} /> View Evidence
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('approvals', detailRec.incident_id)}>
                    <CheckSquare size={12} /> View Approval Status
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
