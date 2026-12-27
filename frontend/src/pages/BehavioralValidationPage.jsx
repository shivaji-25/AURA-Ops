import React, { useMemo, useState } from 'react';
import {
  AlertTriangle, ArrowUpDown, FileSearch, GitBranch, Play, RefreshCw, Search, ShieldCheck, X,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

function friendlyExpected(inv, ev) {
  if (ev?.expected_condition) return ev.expected_condition;
  if (inv?.description) return inv.description;
  return 'Business workflow consistency check';
}

export function BehavioralValidationPage({
  invariants = [],
  evaluations = [],
  violations = [],
  summary = null,
  schedulerStatus = null,
  operationalOnly = true,
  onToggleOperationalOnly,
  userRole = 'VIEWER',
  busyActionKey = null,
  backendUnavailable = false,
  lastUpdated = null,
  onRefresh,
  onEvaluateAll,
  onEvaluateOne,
  onNavigate,
}) {
  const [searchText, setSearchText] = useState('');
  const [serviceFilter, setServiceFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('invariant_code');
  const [sortDir, setSortDir] = useState('asc');
  const [detailItem, setDetailItem] = useState(null);

  const canEvaluate = ['OPERATOR', 'ADMIN', 'SYSTEM_AGENT'].includes(String(userRole).toUpperCase());

  const latestByCode = useMemo(() => {
    const map = {};
    (evaluations || []).forEach((ev) => {
      if (!map[ev.invariant_code]) map[ev.invariant_code] = ev;
    });
    return map;
  }, [evaluations]);

  const services = useMemo(
    () => Array.from(new Set(invariants.map((i) => i.primary_service).filter(Boolean))).sort(),
    [invariants],
  );

  // Derive mutually exclusive counts from latest evaluation per registered rule
  const derivedCounts = useMemo(() => {
    if (invariants.length === 0 && summary) {
      return {
        total: summary.total_registered ?? 0,
        passed: summary.passed ?? 0,
        failed: summary.failed ?? 0,
        insufficient: summary.insufficient_evidence ?? 0,
        notEvaluated: summary.not_evaluated ?? 0,
      };
    }
    let passed = 0;
    let failed = 0;
    let insufficient = 0;
    let notEvaluated = 0;
    invariants.forEach((inv) => {
      const st = latestByCode[inv.invariant_code]?.status || 'NOT_EVALUATED';
      if (st === 'PASSED') passed += 1;
      else if (st === 'FAILED') failed += 1;
      else if (st === 'INSUFFICIENT_EVIDENCE') insufficient += 1;
      else notEvaluated += 1;
    });
    return { total: invariants.length, passed, failed, insufficient, notEvaluated };
  }, [invariants, latestByCode, summary]);

  const latestEvalTs = useMemo(() => {
    const ts = evaluations.map((e) => e.evaluated_at).filter(Boolean).sort().reverse()[0];
    return ts || lastUpdated;
  }, [evaluations, lastUpdated]);

  const filtered = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    const rows = invariants.filter((inv) => {
      const ev = latestByCode[inv.invariant_code];
      const st = ev?.status || 'NOT_EVALUATED';
      if (serviceFilter !== 'ALL' && inv.primary_service !== serviceFilter) return false;
      if (statusFilter !== 'ALL' && st !== statusFilter) return false;
      if (q && !(
        String(inv.invariant_code).toLowerCase().includes(q)
        || String(inv.name || '').toLowerCase().includes(q)
        || String(inv.primary_service || '').toLowerCase().includes(q)
      )) return false;
      return true;
    });
    rows.sort((a, b) => {
      const ea = latestByCode[a.invariant_code];
      const eb = latestByCode[b.invariant_code];
      let va = a[sortBy] ?? '';
      let vb = b[sortBy] ?? '';
      if (sortBy === 'status') { va = ea?.status || 'NOT_EVALUATED'; vb = eb?.status || 'NOT_EVALUATED'; }
      if (sortBy === 'evaluated_at') { va = ea?.evaluated_at || ''; vb = eb?.evaluated_at || ''; }
      const cmp = String(va).localeCompare(String(vb));
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return rows;
  }, [invariants, latestByCode, searchText, serviceFilter, statusFilter, sortBy, sortDir]);

  const toggleSort = (col) => {
    if (sortBy === col) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortBy(col); setSortDir('asc'); }
  };

  const resetFilters = () => {
    setSearchText('');
    setServiceFilter('ALL');
    setStatusFilter('ALL');
    setSortBy('invariant_code');
    setSortDir('asc');
  };

  const schedLabel = schedulerStatus?.enabled
    ? (schedulerStatus.running ? 'Auto-validation ACTIVE' : 'Auto-validation ENABLED')
    : 'Manual / Disabled';

  const coveragePct = derivedCounts.total > 0
    ? Math.round(((derivedCounts.passed + derivedCounts.failed) / derivedCounts.total) * 100)
    : 0;

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Showing last received validation results.
        </div>
      )}

      {/* SECTION 1 — HEADER */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <ShieldCheck size={18} />
              <strong style={{ fontSize: 16 }}>Behavioral Validation</strong>
              <Badge value={schedulerStatus?.enabled ? 'UP' : 'UNKNOWN'} />
              <span className="dim" style={{ fontSize: 11 }}>{schedLabel}</span>
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Last Validation: <span className="mono">{latestEvalTs ? fmtTime(latestEvalTs) : 'Never'}</span>
              {' · '}Evidence Coverage: <strong className="mono">{coveragePct}%</strong> ({derivedCounts.passed + derivedCounts.failed}/{derivedCounts.total} conclusive)
            </div>
          </div>

          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <select aria-label="Filter by service" value={serviceFilter} onChange={(e) => setServiceFilter(e.target.value)}>
              <option value="ALL">All Services</option>
              {services.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select aria-label="Filter by validation status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="ALL">All Statuses</option>
              <option value="PASSED">PASSED</option>
              <option value="FAILED">FAILED</option>
              <option value="INSUFFICIENT_EVIDENCE">INSUFFICIENT_EVIDENCE</option>
              <option value="NOT_EVALUATED">NOT_EVALUATED</option>
            </select>
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!canEvaluate || Boolean(busyActionKey)}
              title={!canEvaluate ? 'Requires OPERATOR role or higher' : 'Evaluate all registered rules (read-only)'}
              onClick={onEvaluateAll}
            >
              <Play size={12} /> {busyActionKey === 'inv:all' ? 'Validating...' : 'Run Validation'}
            </button>
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE CLICKABLE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="bv-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}>
        {[
          { key: 'ALL', label: 'Total Validation Rules', value: derivedCounts.total, color: undefined, sub: 'Registered rules' },
          { key: 'PASSED', label: 'Passed', value: derivedCounts.passed, color: '#22c55e', sub: 'Confirmed valid' },
          { key: 'FAILED', label: 'Failed', value: derivedCounts.failed, color: '#ef4444', sub: 'Confirmed violations' },
          { key: 'INSUFFICIENT_EVIDENCE', label: 'Insufficient Evidence', value: derivedCounts.insufficient, color: '#f59e0b', sub: 'Not counted as failed' },
          { key: 'NOT_EVALUATED', label: 'Not Evaluated', value: derivedCounts.notEvaluated, color: '#94a3b8', sub: 'Pending evaluation' },
        ].map((card) => (
          <div
            key={card.key}
            role="button"
            tabIndex={0}
            className="card"
            onClick={() => setStatusFilter(card.key)}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && setStatusFilter(card.key)}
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

      {/* SECTION 3 — BUSINESS VALIDATION TABLE */}
      <div className="card mt">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search rules"
                placeholder="Search rule ID, operation, service..."
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', minWidth: 230 }}
              />
            </div>
            {onToggleOperationalOnly && (
              <label
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer' }}
                title="Include FIXTURE, SIMULATED, and MANUAL_TEST evaluations"
              >
                <input
                  type="checkbox"
                  checked={operationalOnly === false}
                  onChange={onToggleOperationalOnly}
                />
                Include test data
              </label>
            )}
            <button type="button" className="btn btn-sm" onClick={resetFilters}>Clear Filters</button>
          </div>
          <span className="dim" style={{ fontSize: 12 }}>{filtered.length} of {invariants.length} rule(s)</span>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('invariant_code')}>Rule ID <ArrowUpDown size={10} /></th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('name')}>Business Operation <ArrowUpDown size={10} /></th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('primary_service')}>Affected Service <ArrowUpDown size={10} /></th>
                <th>Expected Behavior</th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('status')}>Latest Status <ArrowUpDown size={10} /></th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('evaluated_at')}>Last Checked <ArrowUpDown size={10} /></th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((inv) => {
                const ev = latestByCode[inv.invariant_code];
                const st = ev?.status || 'NOT_EVALUATED';
                return (
                  <tr key={inv.invariant_code}>
                    <td className="mono" style={{ fontWeight: 700 }}>{inv.invariant_code}</td>
                    <td>{inv.name}</td>
                    <td className="mono">{inv.primary_service}</td>
                    <td style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: 12 }} title={inv.description}>
                      {inv.description}
                    </td>
                    <td><Badge value={st} /></td>
                    <td className="dim mono">{ev?.evaluated_at ? fmtTime(ev.evaluated_at) : '—'}</td>
                    <td>
                      <div className="row" style={{ gap: 6 }}>
                        <button type="button" className="btn btn-sm" onClick={() => setDetailItem({ inv, ev })}>View Details</button>
                        {canEvaluate && onEvaluateOne && (
                          <button
                            type="button"
                            className="btn btn-sm btn-primary"
                            disabled={Boolean(busyActionKey)}
                            onClick={() => onEvaluateOne(inv.invariant_code)}
                          >
                            {busyActionKey === `inv:${inv.invariant_code}` ? 'Running...' : 'Run'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
              {filtered.length === 0 && (
                <tr><td colSpan={7} className="empty">No validation rules match the current filters.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION 4 — RECENT BUSINESS VIOLATIONS (LATEST 5 CONFIRMED FAILED) */}
      <div className="card mt">
        <div className="card-title">
          <span>Recent Business Violations (Confirmed FAILED)</span>
          {derivedCounts.insufficient > 0 && (
            <span className="dim" style={{ fontSize: 11 }}>
              Note: {derivedCounts.insufficient} rule(s) have insufficient evidence and are NOT counted as passed or failed.
            </span>
          )}
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Timestamp</th><th>Rule</th><th>Affected Service</th><th>Problem Description</th><th>Severity</th><th>Source</th><th>Incident</th></tr>
            </thead>
            <tbody>
              {violations.slice(0, 5).map((v) => (
                <tr key={v.evaluation_id}>
                  <td className="dim mono">{fmtTime(v.evaluated_at)}</td>
                  <td className="mono" style={{ fontWeight: 700 }}>{v.invariant_code}</td>
                  <td className="mono">{v.service_name}</td>
                  <td style={{ fontSize: 12, maxWidth: 300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={v.observed_summary}>
                    {v.observed_summary}
                  </td>
                  <td><Badge value={v.severity} /></td>
                  <td className="mono" style={{ fontSize: 11 }}>{v.source_type}</td>
                  <td>
                    {v.incident_id && onNavigate ? (
                      <button type="button" className="btn btn-sm" onClick={() => onNavigate('incidents', v.incident_id)}>
                        #{v.incident_id}
                      </button>
                    ) : '—'}
                  </td>
                </tr>
              ))}
              {violations.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty">
                    No confirmed business violations recorded.
                    {derivedCounts.insufficient > 0 ? ` ${derivedCounts.insufficient} rule(s) cannot currently be evaluated due to missing evidence.` : ''}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION 5 — ON-DEMAND INDIVIDUAL VALIDATION DETAILS SIDE DRAWER */}
      {detailItem && (
        <div
          role="dialog"
          aria-label="Validation rule details"
          style={{
            position: 'fixed', top: 0, right: 0, bottom: 0, width: 'min(470px, 100vw)',
            background: '#0b1220', borderLeft: '1px solid rgba(56,189,248,0.45)',
            zIndex: 60, overflowY: 'auto', padding: 18, boxShadow: '-8px 0 32px rgba(0,0,0,0.55)',
          }}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
            <strong style={{ fontSize: 15 }}>{detailItem.inv.invariant_code} — {detailItem.inv.name}</strong>
            <button type="button" className="btn btn-sm" onClick={() => setDetailItem(null)}><X size={13} /> Close</button>
          </div>

          <div style={{ fontSize: 12.5, lineHeight: 1.6 }}>
            <div className="grid grid-2" style={{ gap: 8, marginBottom: 12 }}>
              <div><span className="dim">Service:</span> <strong className="mono">{detailItem.inv.primary_service}</strong></div>
              <div><span className="dim">Severity:</span> <Badge value={detailItem.inv.severity} /></div>
              <div><span className="dim">Result:</span> <Badge value={detailItem.ev?.status || 'NOT_EVALUATED'} /></div>
              <div><span className="dim">Evidence Source:</span> <span className="mono">{detailItem.ev?.source_type || detailItem.inv.availability}</span></div>
              <div><span className="dim">Evidence Quality:</span> <Badge value={detailItem.ev?.data_quality || 'UNKNOWN'} /></div>
              <div><span className="dim">Evaluated At:</span> <span className="mono">{detailItem.ev?.evaluated_at ? fmtTime(detailItem.ev.evaluated_at) : 'Never'}</span></div>
              <div><span className="dim">Related Incident:</span> <strong className="mono">{detailItem.ev?.incident_id ? `#${detailItem.ev.incident_id}` : 'None'}</strong></div>
              <div><span className="dim">Duration:</span> <span className="mono">{detailItem.ev?.duration_ms != null ? `${Number(detailItem.ev.duration_ms).toFixed(0)} ms` : '—'}</span></div>
            </div>

            <div className="card" style={{ padding: 10, marginBottom: 10 }}>
              <div className="card-title"><span>Description &amp; Expected Condition</span></div>
              <div className="muted" style={{ marginBottom: 6 }}>{detailItem.inv.description}</div>
              <div style={{ fontSize: 12 }}><strong>Expected:</strong> {friendlyExpected(detailItem.inv, detailItem.ev)}</div>
            </div>

            <div className="card" style={{ padding: 10, marginBottom: 12 }}>
              <div className="card-title"><span>Observed Condition &amp; Explanation</span></div>
              {detailItem.ev ? (
                <>
                  <div style={{ marginBottom: 4 }}>{detailItem.ev.observed_summary}</div>
                  {detailItem.ev.explanation && <div className="dim" style={{ fontSize: 12 }}>{detailItem.ev.explanation}</div>}
                </>
              ) : (
                <div className="dim">No evaluation recorded yet.</div>
              )}
            </div>

            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              {canEvaluate && onEvaluateOne && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={Boolean(busyActionKey)}
                  onClick={() => onEvaluateOne(detailItem.inv.invariant_code)}
                >
                  <Play size={12} /> Run Validation
                </button>
              )}
              {detailItem.ev?.incident_id && onNavigate && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('evidence', detailItem.ev.incident_id)}>
                    <FileSearch size={12} /> View Evidence
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('incidents', detailItem.ev.incident_id)}>
                    <AlertTriangle size={12} /> View Incident
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('rca', detailItem.ev.incident_id)}>
                    <GitBranch size={12} /> View Root Cause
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
