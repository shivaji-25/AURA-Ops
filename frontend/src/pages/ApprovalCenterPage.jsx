import React, { useMemo, useState } from 'react';
import {
  AlertTriangle, ArrowUpDown, Check, CheckSquare, FileSearch,
  RefreshCw, Search, Wrench, X,
} from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

function friendlyAction(code) {
  return String(code || 'Recovery Action').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function effectiveStatus(approval, nowMs) {
  const st = String(approval?.status || 'UNKNOWN').toUpperCase();
  if (st === 'PENDING' && approval?.expires_at) {
    const exp = new Date(approval.expires_at).getTime();
    if (!Number.isNaN(exp) && nowMs >= exp) return 'EXPIRED';
  }
  return st;
}

function remainingValidity(expiresAt, nowMs) {
  if (!expiresAt) return 'Unknown';
  const exp = new Date(expiresAt).getTime();
  if (Number.isNaN(exp)) return 'Unknown';
  const diffMs = exp - nowMs;
  if (diffMs <= 0) return 'Expired';
  const mins = Math.floor(diffMs / 60000);
  if (mins >= 60) return `${Math.floor(mins / 60)}h ${mins % 60}m remaining`;
  if (mins >= 1) return `${mins}m remaining`;
  return '<1m remaining';
}

export function ApprovalCenterPage({
  approvals = [],
  recommendations = [],
  operationalOnly = true,
  onToggleOperationalOnly,
  userRole = 'VIEWER',
  currentUsername = '',
  busyApprovalId = null,
  backendUnavailable = false,
  lastUpdated = null,
  onRefresh,
  onApprove,
  onReject,
  onRequestInvestigation,
  onNavigate,
}) {
  const [searchText, setSearchText] = useState('');
  const [serviceFilter, setServiceFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [riskFilter, setRiskFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);
  const [reviewItem, setReviewItem] = useState(null);
  const [comment, setComment] = useState('');
  const [confirmDecision, setConfirmDecision] = useState(null); // 'APPROVE' | 'REJECT' | null
  const [showAllHistory, setShowAllHistory] = useState(false);
  const pageSize = 15;

  const canDecide = String(userRole).toUpperCase() === 'APPROVER';
  const nowMs = Date.now();

  const recById = useMemo(() => {
    const m = {};
    recommendations.forEach((r) => { m[r.action_id] = r; });
    return m;
  }, [recommendations]);

  const enriched = useMemo(() => (
    approvals.map((a) => {
      const rec = recById[a.action_id] || null;
      const effStatus = effectiveStatus(a, nowMs);
      return {
        ...a,
        effStatus,
        rec,
        service_name: rec?.target_service_name || '—',
        action_code: rec?.action_code || '—',
        risk_level: rec?.risk_level || 'UNKNOWN',
        explanation: rec?.explanation || '',
        execution_mode: rec?.execution_mode || 'SIMULATION_ONLY',
      };
    })
  ), [approvals, recById, nowMs]);

  const services = useMemo(
    () => Array.from(new Set(enriched.map((x) => x.service_name).filter((s) => s && s !== '—'))).sort(),
    [enriched],
  );

  // Full-dataset KPI counts (never computed from paginated slice)
  const kpis = useMemo(() => {
    let pending = 0;
    let approved = 0;
    let rejected = 0;
    let expired = 0;
    enriched.forEach((x) => {
      if (x.effStatus === 'PENDING') pending += 1;
      else if (x.effStatus === 'APPROVED') approved += 1;
      else if (x.effStatus === 'REJECTED') rejected += 1;
      else if (x.effStatus === 'EXPIRED') expired += 1;
    });
    return { total: enriched.length, pending, approved, rejected, expired };
  }, [enriched]);

  const filtered = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    const rows = enriched.filter((x) => {
      if (serviceFilter !== 'ALL' && x.service_name !== serviceFilter) return false;
      if (statusFilter !== 'ALL' && x.effStatus !== statusFilter) return false;
      if (riskFilter !== 'ALL' && String(x.risk_level).toUpperCase() !== riskFilter) return false;
      if (q && !(
        String(x.approval_id).includes(q)
        || String(x.approval_uid || '').toLowerCase().includes(q)
        || String(x.incident_id).includes(q)
        || String(x.service_name).toLowerCase().includes(q)
        || String(x.action_code).toLowerCase().includes(q)
        || String(x.requested_by || '').toLowerCase().includes(q)
      )) return false;
      return true;
    });
    rows.sort((a, b) => {
      // Pending requests always float above completed decisions when sorting by created_at
      if (sortBy === 'created_at') {
        const pa = a.effStatus === 'PENDING' ? 0 : 1;
        const pb = b.effStatus === 'PENDING' ? 0 : 1;
        if (pa !== pb) return pa - pb;
      }
      const va = a[sortBy] ?? '';
      const vb = b[sortBy] ?? '';
      const cmp = String(va).localeCompare(String(vb), undefined, { numeric: true });
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return rows;
  }, [enriched, searchText, serviceFilter, statusFilter, riskFilter, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const pagedRows = filtered.slice((page - 1) * pageSize, page * pageSize);

  const historyRows = useMemo(
    () => enriched.filter((x) => x.effStatus !== 'PENDING').sort((a, b) => String(b.decided_at || b.created_at).localeCompare(String(a.decided_at || a.created_at))),
    [enriched],
  );
  const visibleHistory = showAllHistory ? historyRows : historyRows.slice(0, 5);

  const toggleSort = (col) => {
    if (sortBy === col) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortBy(col); setSortDir('desc'); }
  };

  const resetFilters = () => {
    setSearchText('');
    setServiceFilter('ALL');
    setStatusFilter('ALL');
    setRiskFilter('ALL');
    setPage(1);
  };

  const openReview = (item) => {
    setReviewItem(item);
    setComment('');
    setConfirmDecision(null);
  };

  const closeReview = () => {
    setReviewItem(null);
    setComment('');
    setConfirmDecision(null);
  };

  const reviewIsExpired = reviewItem ? reviewItem.effStatus === 'EXPIRED' : false;
  const reviewIsDecided = reviewItem ? !['PENDING'].includes(reviewItem.effStatus) : false;
  const reviewIsSelf = Boolean(
    reviewItem
    && currentUsername
    && reviewItem.requested_by === currentUsername
    && ['HIGH', 'CRITICAL'].includes(String(reviewItem.risk_level).toUpperCase()),
  );
  const reviewBusy = reviewItem && busyApprovalId === reviewItem.approval_id;
  const disableReason = !canDecide
    ? `Requires APPROVER or ADMIN role (current: ${userRole}).`
    : (reviewIsExpired
        ? 'Approval request has expired and can no longer be decided.'
        : (reviewIsDecided
            ? `Request already finalized as ${reviewItem?.effStatus}.`
            : (reviewIsSelf
                ? 'Separation of duties: requester cannot approve or reject their own HIGH/CRITICAL request.'
                : null)));

  const handleConfirm = async () => {
    if (!reviewItem || !confirmDecision || disableReason) return;
    const rationale = comment.trim() || (confirmDecision === 'APPROVE' ? 'Approved via Approval Center.' : '');
    if (confirmDecision === 'REJECT' && !rationale) return;
    if (confirmDecision === 'APPROVE' && onApprove) {
      await onApprove(reviewItem.approval_id, rationale);
    } else if (confirmDecision === 'REJECT' && onReject) {
      await onReject(reviewItem.approval_id, rationale);
    }
    closeReview();
  };

  const affectedDeps = reviewItem?.rec?.blast_radius_json?.affected_services || reviewItem?.rec?.blast_radius_json?.nodes || [];

  return (
    <div>
      {backendUnavailable && (
        <div className="banner-err" role="alert">
          AURA-Ops backend is temporarily unreachable. Decision controls are disabled until connection resumes.
        </div>
      )}

      {/* SECTION 1 — HEADER */}
      <div className="card">
        <div className="row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
              <CheckSquare size={18} />
              <strong style={{ fontSize: 16 }}>Approval Center</strong>
              <Badge value={kpis.pending > 0 ? 'PENDING' : 'UP'} label={`${kpis.pending} Pending`} />
              <span className="sim-pill">SIMULATION_ONLY</span>
            </div>
            <div className="dim mt" style={{ fontSize: 12 }}>
              Last Refresh: <span className="mono">{lastUpdated ? fmtTime(lastUpdated) : '—'}</span>
              {' · '}Approvals authorize simulated review only — zero automatic execution.
            </div>
          </div>

          <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative' }}>
              <Search size={12} style={{ position: 'absolute', left: 8, top: 8, color: '#94a3b8' }} />
              <input
                type="text"
                aria-label="Search approvals"
                placeholder="Search ID, incident, service..."
                value={searchText}
                onChange={(e) => { setSearchText(e.target.value); setPage(1); }}
                style={{ padding: '4px 8px 4px 26px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', width: 195 }}
              />
            </div>
            <select aria-label="Filter by service" value={serviceFilter} onChange={(e) => { setServiceFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Services</option>
              {services.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select aria-label="Filter by status" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Statuses</option>
              <option value="PENDING">PENDING</option>
              <option value="APPROVED">APPROVED</option>
              <option value="REJECTED">REJECTED</option>
              <option value="EXPIRED">EXPIRED</option>
            </select>
            <select aria-label="Filter by risk" value={riskFilter} onChange={(e) => { setRiskFilter(e.target.value); setPage(1); }}>
              <option value="ALL">All Risks</option>
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={12} /> Refresh
            </button>
          </div>
        </div>
      </div>

      {/* SECTION 2 — FIVE CLICKABLE SUMMARY KPI CARDS */}
      <div className="grid grid-5 mt" data-testid="ac-kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(165px, 1fr))' }}>
        {[
          { key: 'ALL', label: 'Total Requests', value: kpis.total, color: undefined, sub: 'All persisted requests' },
          { key: 'PENDING', label: 'Pending Approval', value: kpis.pending, color: '#eab308', sub: 'Awaiting review' },
          { key: 'APPROVED', label: 'Approved', value: kpis.approved, color: '#22c55e', sub: 'Authorized (not executed)' },
          { key: 'REJECTED', label: 'Rejected', value: kpis.rejected, color: '#ef4444', sub: 'Declined by reviewer' },
          { key: 'EXPIRED', label: 'Expired', value: kpis.expired, color: '#94a3b8', sub: 'Validity window elapsed' },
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

      {/* SECTION 3 — PENDING & FILTERED APPROVAL REQUESTS TABLE */}
      <div className="card mt">
        <div className="card-title">
          <span>Approval Requests ({filtered.length})</span>
          <div className="row" style={{ gap: 8 }}>
            {onToggleOperationalOnly && (
              <label
                style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--text-dim)', cursor: 'pointer', fontWeight: 400 }}
                title="Include approvals linked to MANUAL_TEST, SIMULATED, FIXTURE, and integration-test incidents"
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
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('approval_id')}>Approval ID <ArrowUpDown size={10} /></th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('incident_id')}>Incident <ArrowUpDown size={10} /></th>
                <th>Affected Service</th>
                <th>Requested Action</th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('risk_level')}>Risk <ArrowUpDown size={10} /></th>
                <th>Requested By</th>
                <th style={{ cursor: 'pointer' }} onClick={() => toggleSort('created_at')}>Requested <ArrowUpDown size={10} /></th>
                <th>Expiration</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {pagedRows.map((a) => (
                <tr key={a.approval_id}>
                  <td className="mono">#{a.approval_id}</td>
                  <td className="mono">#{a.incident_id}</td>
                  <td className="mono">{a.service_name}</td>
                  <td style={{ fontWeight: 600 }}>{friendlyAction(a.action_code)}</td>
                  <td><Badge value={a.risk_level} /></td>
                  <td className="mono">{a.requested_by}</td>
                  <td className="dim mono">{fmtTime(a.created_at)}</td>
                  <td className="dim mono" style={{ fontSize: 11.5 }}>{a.effStatus === 'PENDING' ? remainingValidity(a.expires_at, nowMs) : fmtTime(a.expires_at)}</td>
                  <td><Badge value={a.effStatus} /></td>
                  <td>
                    <button type="button" className="btn btn-sm" onClick={() => openReview(a)}>Review</button>
                  </td>
                </tr>
              ))}
              {pagedRows.length === 0 && (
                <tr>
                  <td colSpan={10} className="empty">
                    {statusFilter === 'PENDING' ? 'No pending recovery approval requests.' : 'No approval requests match the current filters.'}
                  </td>
                </tr>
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

      {/* SECTION 5 — RECENT APPROVAL HISTORY */}
      <div className="card mt">
        <div className="card-title">
          <span>Recent Approval History ({historyRows.length} decided)</span>
          {historyRows.length > 5 && (
            <button type="button" className="btn btn-sm" onClick={() => setShowAllHistory((v) => !v)}>
              {showAllHistory ? 'Show Latest 5' : `View All History (${historyRows.length})`}
            </button>
          )}
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Approval ID</th><th>Affected Service</th><th>Requested Action</th><th>Decision</th><th>Reviewer</th><th>Decided At</th><th>Reason</th></tr>
            </thead>
            <tbody>
              {visibleHistory.map((h) => (
                <tr key={`hist-${h.approval_id}`}>
                  <td className="mono">#{h.approval_id}</td>
                  <td className="mono">{h.service_name}</td>
                  <td>{friendlyAction(h.action_code)}</td>
                  <td><Badge value={h.effStatus} /></td>
                  <td className="mono">{h.decided_by || '—'}</td>
                  <td className="dim mono">{fmtTime(h.decided_at || h.expires_at)}</td>
                  <td style={{ fontSize: 12, maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{h.rationale || '—'}</td>
                </tr>
              ))}
              {visibleHistory.length === 0 && (
                <tr><td colSpan={7} className="empty">No historical approval decisions yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION 4 — ON-DEMAND APPROVAL REQUEST REVIEW DRAWER */}
      {reviewItem && (
        <div
          role="dialog"
          aria-label="Approval request review"
          style={{
            position: 'fixed', top: 0, right: 0, bottom: 0, width: 'min(480px, 100vw)',
            background: '#0b1220', borderLeft: '1px solid rgba(56,189,248,0.45)',
            zIndex: 60, overflowY: 'auto', padding: 18, boxShadow: '-8px 0 32px rgba(0,0,0,0.55)',
          }}
        >
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
            <strong style={{ fontSize: 15 }}>Review Approval #{reviewItem.approval_id}</strong>
            <button type="button" className="btn btn-sm" onClick={closeReview}><X size={13} /> Close</button>
          </div>
          <div style={{ fontSize: 12.5, lineHeight: 1.6 }}>
            <div className="grid grid-2" style={{ gap: 8, marginBottom: 12 }}>
              <div><span className="dim">Approval UID:</span> <span className="mono">{reviewItem.approval_uid}</span></div>
              <div><span className="dim">Recommendation:</span> <span className="mono">#{reviewItem.action_id}</span></div>
              <div><span className="dim">Incident:</span> <strong className="mono">#{reviewItem.incident_id}</strong></div>
              <div><span className="dim">Affected Service:</span> <strong className="mono">{reviewItem.service_name}</strong></div>
              <div><span className="dim">Requested Action:</span> <strong>{friendlyAction(reviewItem.action_code)}</strong></div>
              <div><span className="dim">Risk Level:</span> <Badge value={reviewItem.risk_level} /></div>
              <div><span className="dim">Requested By:</span> <span className="mono">{reviewItem.requested_by}</span></div>
              <div><span className="dim">Validity:</span> <strong className="mono">{remainingValidity(reviewItem.expires_at, nowMs)}</strong></div>
              <div><span className="dim">Execution Mode:</span> <Badge value={reviewItem.execution_mode} /></div>
              <div><span className="dim">Status:</span> <Badge value={reviewItem.effStatus} /></div>
            </div>

            <div className="card" style={{ padding: 10, marginBottom: 10 }}>
              <div className="card-title"><span>Reason &amp; Potential Impact</span></div>
              <div style={{ marginBottom: 4 }}>{reviewItem.explanation || 'No recommendation explanation attached.'}</div>
              {affectedDeps.length > 0 && (
                <div className="dim" style={{ fontSize: 11.5 }}>Affected dependencies: <span className="mono">{affectedDeps.join(', ')}</span></div>
              )}
            </div>

            <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
              {onNavigate && (
                <>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('recommendations', reviewItem.incident_id)}><Wrench size={12} /> View Recommendation</button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('incidents', reviewItem.incident_id)}><AlertTriangle size={12} /> View Incident</button>
                  <button type="button" className="btn btn-sm" onClick={() => onNavigate('evidence', reviewItem.incident_id)}><FileSearch size={12} /> View Evidence</button>
                </>
              )}
            </div>

            {/* DECISION SECTION */}
            <div className="card" style={{ padding: 12, borderColor: disableReason ? '#475569' : '#38bdf8' }}>
              <div className="card-title"><span>Reviewer Decision</span></div>
              {disableReason && (
                <div className="dim" style={{ fontSize: 12, marginBottom: 8 }}>{disableReason}</div>
              )}
              <textarea
                aria-label="Reviewer comment"
                placeholder="Reviewer comment (required for rejection)..."
                value={comment}
                disabled={Boolean(disableReason) || backendUnavailable || Boolean(reviewBusy)}
                onChange={(e) => setComment(e.target.value)}
                rows={3}
                style={{ width: '100%', padding: 8, borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0', marginBottom: 8 }}
              />
              {!confirmDecision ? (
                <div className="row" style={{ gap: 8 }}>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={Boolean(disableReason) || backendUnavailable || Boolean(reviewBusy)}
                    onClick={() => setConfirmDecision('APPROVE')}
                  >
                    <Check size={12} /> Approve
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    disabled={Boolean(disableReason) || backendUnavailable || Boolean(reviewBusy) || !comment.trim()}
                    title={!comment.trim() ? 'Enter a rejection reason first' : 'Reject this approval request'}
                    onClick={() => setConfirmDecision('REJECT')}
                  >
                    <X size={12} /> Reject
                  </button>
                  {onRequestInvestigation && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={Boolean(disableReason) || backendUnavailable || Boolean(reviewBusy) || !comment.trim()}
                      title={!comment.trim() ? 'Enter review notes first' : 'Return incident to INVESTIGATING for further evidence'}
                      onClick={async () => {
                        await onRequestInvestigation(reviewItem.approval_id, comment.trim());
                        closeReview();
                      }}
                    >
                      Request Review
                    </button>
                  )}
                </div>
              ) : (
                <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                  <span style={{ fontSize: 12 }}>Confirm <strong>{confirmDecision}</strong> for Approval #{reviewItem.approval_id}?</span>
                  <button type="button" className={`btn btn-sm ${confirmDecision === 'APPROVE' ? 'btn-primary' : 'btn-danger'}`} disabled={Boolean(reviewBusy)} onClick={handleConfirm}>
                    {reviewBusy ? 'Submitting...' : `Confirm ${confirmDecision === 'APPROVE' ? 'Approve' : 'Reject'}`}
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => setConfirmDecision(null)}>Cancel</button>
                </div>
              )}
              <div className="dim mt" style={{ fontSize: 11 }}>
                Approval does NOT execute any recovery action automatically.
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
