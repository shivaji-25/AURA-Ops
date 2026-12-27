import React, { useMemo, useState } from 'react';
import {
  AlertTriangle, ArrowUpDown, CheckSquare, FileSearch, History,
  RefreshCw, Search, Wrench, X,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

function friendlyAction(code) {
  return String(code || 'Recovery Action').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function verifOutcome(rec) {
  const st = String(rec?.verification?.status || '').toUpperCase();
  if (!st) return 'PENDING';
  return st;
}

function boolCheck(val) {
  if (val === true) return 'PASSED';
  if (val === false) return 'FAILED';
  return 'INSUFFICIENT_EVIDENCE';
}

export function RecoveryVerificationPage({
  records = [],
  operationalOnly = true,
  onToggleOperationalOnly,
  backendUnavailable = false,
  lastUpdated = null,
  onRefresh,
  onNavigate,
}) {
  const [searchText, setSearchText] = useState('');
  const [serviceFilter, setServiceFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('started_at');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);
  const [selectedRecord, setSelectedRecord] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const pageSize = 15;

  const services = useMemo(
    () => Array.from(new Set(records.map((r) => r.target_service_name).filter(Boolean))).sort(),
    [records],
  );

  // Execution-level KPI counts across all retrieved recovery attempts (never recommendations/approvals)
  const kpis = useMemo(() => {
    let success = 0;
    let failure = 0;
    let inconclusive = 0;
    let pending = 0;
    records.forEach((r) => {
      const st = verifOutcome(r);
      if (st === 'VERIFIED_SUCCESS') success += 1;
      else if (st === 'VERIFIED_FAILURE' || st === 'PARTIAL_RECOVERY') failure += 1;
      else if (st === 'INCONCLUSIVE' || st === 'INSUFFICIENT_EVIDENCE') inconclusive += 1;
      else pending += 1;
    });
    return { total: records.length, success, failure, inconclusive, pending };
  }, [records]);

  const filtered = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    const rows = records.filter((r) => {
      const ex = r.execution || {};
      const st = verifOutcome(r);
      if (serviceFilter !== 'ALL' && r.target_service_name !== serviceFilter) return false;
      if (statusFilter === 'VERIFIED_FAILURE') {
        if (st !== 'VERIFIED_FAILURE' && st !== 'PARTIAL_RECOVERY') return false;
      } else if (statusFilter === 'INCONCLUSIVE') {
        if (st !== 'INCONCLUSIVE' && st !== 'INSUFFICIENT_EVIDENCE') return false;
      } else if (statusFilter !== 'ALL' && st !== statusFilter) return false;
      if (q && !(
        String(ex.execution_uid || '').toLowerCase().includes(q)
        || String(ex.incident_id || '').includes(q)
        || String(r.target_service_name || '').toLowerCase().includes(q)
        || String(r.action_code || '').toLowerCase().includes(q)
      )) return false;
      return true;
    });
    rows.sort((a, b) => {
      const ea = a.execution || {};
      const eb = b.execution || {};
      const va = sortBy === 'status' ? verifOutcome(a) : (ea[sortBy] ?? '');
      const vb = sortBy === 'status' ? verifOutcome(b) : (eb[sortBy] ?? '');
      const cmp = String(va).localeCompare(String(vb), undefined, { numeric: true });
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return rows;
  }, [records, searchText, serviceFilter, statusFilter, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const pagedRows = filtered.slice((page - 1) * pageSize, page * pageSize);

  const toggleSort = (col) => {
    if (sortBy === col) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortBy(col); setSortDir('desc'); }
  };

  const resetFilters = () => {
    setSearchText('');
    setServiceFilter('ALL');
    setStatusFilter('ALL');
    setPage(1);
  };

  const active = selectedRecord || pagedRows[0] || null;
  const activeEx = active?.execution || null;
  const activeVer = active?.verification || null;
  const postState = activeEx?.simulated_post_state_json || {};
  const verDetails = activeVer?.details_json || {};

  const checklist = activeEx ? [
    { label: 'Recovery action completed (simulated)', required: true, result: activeEx.status === 'SIMULATED_COMPLETED' ? 'PASSED' : 'FAILED' },
    { label: 'Service availability verified', required: true, result: activeVer ? boolCheck(activeVer.health_check_passed) : 'PENDING' },
    { label: 'Metrics stability confirmed', required: true, result: activeVer ? boolCheck(activeVer.metrics_stable) : 'PENDING' },
    { label: 'Behavioral validation satisfied', required: false, result: activeVer ? boolCheck(activeVer.invariants_passed) : 'PENDING' },
    { label: 'Rollback required?', required: false, result: activeEx.rollback_outcome && activeEx.rollback_outcome !== 'NONE' ? activeEx.rollback_outcome : 'NOT_APPLICABLE' },
  ] : [];

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Showing last received verification records.
        </div>
      )}

      {/* SECTION 1 — HEADER */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <CheckSquare size={18} />
              <strong style={{ fontSize: 16 }}>Recovery Verification</strong>
              <span className="sim-pill">SIMULATION_ONLY</span>
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Last Updated: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
              {' · '}All results below are simulated verifications — zero real CineBook services were modified.
            </div>
          </div>

          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search recovery executions"
                placeholder="Search UID, incident, service..."
                value={searchText}
                onChange={(e) => { setSearchText(e.target.value); setPage(1); }}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', width: 195 }}
              />
            </div>
            <select aria-label="Filter by service" value={serviceFilter} onChange={(e) => { setServiceFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Services</option>
              {services.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select aria-label="Filter by verification status" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Statuses</option>
              <option value="VERIFIED_SUCCESS">VERIFIED_SUCCESS</option>
              <option value="VERIFIED_FAILURE">VERIFIED_FAILURE</option>
              <option value="INCONCLUSIVE">INCONCLUSIVE</option>
              <option value="PENDING">PENDING</option>
            </select>
            {onToggleOperationalOnly && (
              <label
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer' }}
                title="Include executions linked to MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents"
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
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE CLICKABLE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="rv-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        {[
          { key: 'ALL', label: 'Total Recovery Attempts', value: kpis.total, color: undefined, sub: 'SIMULATION_ONLY executions' },
          { key: 'VERIFIED_SUCCESS', label: 'Verified Success', value: kpis.success, color: '#22c55e', sub: 'Simulated check passed' },
          { key: 'VERIFIED_FAILURE', label: 'Verified Failure', value: kpis.failure, color: '#ef4444', sub: 'Failed / partial recovery' },
          { key: 'INCONCLUSIVE', label: 'Inconclusive', value: kpis.inconclusive, color: '#f59e0b', sub: 'Missing evidence' },
          { key: 'PENDING', label: 'Verification Pending', value: kpis.pending, color: '#38bdf8', sub: 'Awaiting verification' },
        ].map((card) => (
          <div
            key={card.key}
            role="button"
            tabIndex={0}
            className="card"
            onClick={() => { setStatusFilter(card.key); setPage(1); }}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (setStatusFilter(card.key), setPage(1))}
            style={{
              cursor: 'pointer',
              borderColor: statusFilter === card.key && card.key !== 'ALL' ? '#38bdf8' : undefined,
            }}
          >
            <div className="card-title">{card.label}</div>
            <div className="kpi-val" style={card.color ? { color: card.color } : undefined}>{card.value}</div>
            <div className="dim" style={{ fontSize: 11 }}>{card.sub}</div>
          </div>
        ))}
      </div>

      {/* SECTION 3 — RECOVERY VERIFICATION TABLE */}
      <div className="card mt">
        <div className="card-title">
          <span>Recovery Verification Records ({filtered.length})</span>
          <button type="button" className="btn btn-sm" onClick={resetFilters}>Clear Filters</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Execution UID</th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('incident_id')}>Incident <ArrowUpDown size={10} /></th>
                <th>Affected Service</th>
                <th>Recovery Action</th>
                <th>Mode</th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('started_at')}>Executed <ArrowUpDown size={10} /></th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('status')}>Verification <ArrowUpDown size={10} /></th>
                <th>Duration</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {pagedRows.map((r) => {
                const ex = r.execution || {};
                const st = verifOutcome(r);
                const isSel = activeEx?.execution_uid === ex.execution_uid;
                return (
                  <tr
                    key={ex.rec_execution_id}
                    onClick={() => setSelectedRecord(r)}
                    style={{ cursor: 'pointer', background: isSel ? 'rgba(56,189,248,0.1)' : undefined }}
                  >
                    <td className="mono">{ex.execution_uid}</td>
                    <td className="mono">#{ex.incident_id}</td>
                    <td className="mono">{r.target_service_name || '—'}</td>
                    <td style={{ fontWeight: 600 }}>{friendlyAction(r.action_code)}</td>
                    <td><Badge value={ex.execution_mode} /></td>
                    <td className="dim mono">{fmtTime(ex.started_at)}</td>
                    <td><Badge value={st} /></td>
                    <td className="mono">{ex.duration_ms != null ? `${Number(ex.duration_ms).toFixed(0)} ms` : '—'}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={(ev) => { ev.stopPropagation(); setSelectedRecord(r); setDrawerOpen(true); }}
                      >
                        View Details
                      </button>
                    </td>
                  </tr>
                );
              })}
              {pagedRows.length === 0 && (
                <tr><td colSpan={9} className="empty">No recovery attempts are available for verification.</td></tr>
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

      {/* ROW 4 — BEFORE & AFTER RECOVERY | VERIFICATION CHECKLIST */}
      {activeEx && (
        <div className="grid grid-2 mt">
          {/* SECTION 4 — BEFORE AND AFTER RECOVERY */}
          <div className="card">
            <div className="card-title">
              <span>Before and After Recovery ({activeEx.execution_uid})</span>
              <Badge value={activeVer?.observation_kind || 'SIMULATED_VERIFICATION'} />
            </div>
            <div className="dim" style={{ fontSize: 11, marginBottom: 8 }}>
              This result was generated in simulation mode. No real CineBook service was modified.
            </div>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Parameter</th><th>Before</th><th>After (Simulated)</th><th>Result</th></tr></thead>
                <tbody>
                  <tr>
                    <td>Service Availability</td>
                    <td className="dim">N/A (not snapshotted)</td>
                    <td className="mono">{postState.service_up != null ? (postState.service_up === 1 ? 'UP' : 'DOWN') : 'N/A'}</td>
                    <td><Badge value={activeVer ? boolCheck(activeVer.health_check_passed) : 'PENDING'} /></td>
                  </tr>
                  <tr>
                    <td>Simulated Error Rate</td>
                    <td className="dim">N/A (not snapshotted)</td>
                    <td className="mono">{postState.error_rate != null ? `${(Number(postState.error_rate) * 100).toFixed(2)}%` : 'N/A'}</td>
                    <td><Badge value={activeVer ? boolCheck(activeVer.metrics_stable) : 'PENDING'} /></td>
                  </tr>
                  <tr>
                    <td>Behavioral Validation</td>
                    <td className="dim">N/A</td>
                    <td className="mono">{postState.invariants_state || verDetails.invariants_state || 'INSUFFICIENT_EVIDENCE'}</td>
                    <td><Badge value={activeVer ? boolCheck(activeVer.invariants_passed) : 'PENDING'} /></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          {/* SECTION 5 — VERIFICATION CHECKLIST */}
          <div className="card">
            <div className="card-title"><span>Verification Checklist</span></div>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Check</th><th>Type</th><th>Result</th></tr></thead>
                <tbody>
                  {checklist.map((item) => (
                    <tr key={item.label}>
                      <td>{item.label}</td>
                      <td className="dim" style={{ fontSize: 11 }}>{item.required ? 'Required' : 'Optional'}</td>
                      <td><Badge value={item.result} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* SECTION 6 — ON-DEMAND INDIVIDUAL RECOVERY DETAILS SIDE DRAWER */}
      {drawerOpen && activeEx && (
        <div
          role="dialog"
          aria-label="Recovery verification details"
          style={{
            position: 'fixed', top: 0, right: 0, bottom: 0, width: 'min(480px, 100vw)',
            background: '#0b1220', borderLeft: '1px solid rgba(56,189,248,0.45)',
            zIndex: 60, overflowY: 'auto', padding: 18, boxShadow: '-8px 0 32px rgba(0,0,0,0.55)',
          }}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
            <strong style={{ fontSize: 15 }}>Recovery {activeEx.execution_uid}</strong>
            <button type="button" className="btn btn-sm" onClick={() => setDrawerOpen(false)}><X size={13} /> Close</button>
          </div>
          <div className="banner-info" style={{ fontSize: 11.5, marginBottom: 10 }}>
            This result was generated in simulation mode. No real CineBook service was modified. Real incidents are NEVER auto-resolved by simulation.
          </div>
          <div style={{ fontSize: 12.5, lineHeight: 1.6 }}>
            <div className="grid grid-2" style={{ gap: 8, marginBottom: 12 }}>
              <div><span className="dim">Verification ID:</span> <span className="mono">{activeVer ? `VER-${activeVer.verification_id}` : 'Pending'}</span></div>
              <div><span className="dim">Incident:</span> <strong className="mono">#{activeEx.incident_id}</strong></div>
              <div><span className="dim">Recommendation:</span> <span className="mono">#{activeEx.action_id}</span></div>
              <div><span className="dim">Service:</span> <strong className="mono">{active.target_service_name || '—'}</strong></div>
              <div><span className="dim">Action:</span> <strong>{friendlyAction(active.action_code)}</strong></div>
              <div><span className="dim">Scenario:</span> <Badge value={activeEx.scenario} /></div>
              <div><span className="dim">Execution Status:</span> <Badge value={activeEx.status} /></div>
              <div><span className="dim">Verification:</span> <Badge value={verifOutcome(active)} /></div>
              <div><span className="dim">Rollback Outcome:</span> <Badge value={activeEx.rollback_outcome} /></div>
              <div><span className="dim">Duration:</span> <span className="mono">{Number(activeEx.duration_ms || 0).toFixed(1)} ms</span></div>
              <div><span className="dim">Executed At:</span> <span className="mono">{fmtTime(activeEx.started_at)}</span></div>
              <div><span className="dim">Verified At:</span> <span className="mono">{activeVer ? fmtTime(activeVer.verified_at) : '—'}</span></div>
            </div>

            <div className="card" style={{ padding: 10, marginBottom: 12 }}>
              <div className="card-title"><span>Outcome Summary</span></div>
              <div style={{ marginBottom: 4 }}>{activeVer?.summary || activeEx.result_summary}</div>
              <div className="dim" style={{ fontSize: 11.5 }}>Real incident resolved? <strong>NO (SIMULATION_ONLY)</strong></div>
            </div>

            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              {onNavigate && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('incidents', activeEx.incident_id)}><AlertTriangle size={12} /> View Incident</button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('evidence', activeEx.incident_id)}><FileSearch size={12} /> View Evidence</button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('recommendations', activeEx.incident_id)}><Wrench size={12} /> View Recommendation</button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('audit', activeEx.incident_id)}><History size={12} /> View Audit History</button>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
