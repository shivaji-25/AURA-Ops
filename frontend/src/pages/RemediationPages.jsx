import React from 'react';
import { Check, Play, ShieldCheck, X } from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

export function RecommendationsPage({ recommendations, actions, onSimulate }) {
  return (
    <div>
      <div className="banner-info">
        <strong>SIMULATION_ONLY Mode:</strong> All remediation actions are strictly simulated. Zero real container restarts, zero Docker socket access, and real incidents are never auto-resolved.
      </div>
      <div className="card">
        <div className="card-title"><span>Remediation Recommendations ({recommendations.length})</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Incident</th><th>Action</th><th>Target</th><th>Risk</th><th>Policy</th><th></th></tr></thead>
            <tbody>
              {recommendations.map((r) => (
                <tr key={r.action_id}>
                  <td className="mono">#{r.action_id}</td>
                  <td className="mono">#{r.incident_id}</td>
                  <td className="mono">{r.action_code}</td>
                  <td className="mono">{r.target_service_name}</td>
                  <td><Badge value={r.risk_level} /></td>
                  <td><Badge value={r.policy_decision} /></td>
                  <td>
                    <button className="btn btn-sm" onClick={() => onSimulate(r.action_id)}>
                      <Play size={11} /> Simulate
                    </button>
                  </td>
                </tr>
              ))}
              {recommendations.length === 0 && <tr><td colSpan={7} className="empty">No recommendations generated yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card mt">
        <div className="card-title"><span>Allowlisted Recovery Actions ({actions.length})</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Action Code</th><th>Mode</th><th>Risk</th><th>Reversibility</th><th>Approval</th><th>Max Blast</th></tr></thead>
            <tbody>
              {actions.map((a) => (
                <tr key={a.action_code}>
                  <td className="mono">{a.action_code}</td>
                  <td><Badge value={a.execution_mode} /></td>
                  <td><Badge value={a.risk_level} /></td>
                  <td><Badge value={a.reversibility} /></td>
                  <td>{a.approval_required ? 'Required' : 'Advisory'}</td>
                  <td className="mono">{a.max_blast_radius_nodes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function ApprovalsPage({ approvals, onApprove, onReject }) {
  return (
    <div className="card">
      <div className="card-title"><span>Human Approval Center ({approvals.length})</span><span className="dim">Requires APPROVER or ADMIN JWT • SoD enforced</span></div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>UID</th><th>Action</th><th>Incident</th><th>Requested By</th><th>Status</th><th>Expires</th><th>Decision</th></tr></thead>
          <tbody>
            {approvals.map((a) => (
              <tr key={a.approval_id}>
                <td className="mono">#{a.approval_id}</td>
                <td className="mono">{a.approval_uid}</td>
                <td className="mono">#{a.action_id}</td>
                <td className="mono">#{a.incident_id}</td>
                <td className="mono">{a.requested_by}</td>
                <td><Badge value={a.status} /></td>
                <td className="dim">{fmtTime(a.expires_at)}</td>
                <td>
                  {a.status === 'PENDING' ? (
                    <div className="row">
                      <button className="btn btn-primary btn-sm" onClick={() => onApprove(a.approval_id)}><Check size={11} /> Approve</button>
                      <button className="btn btn-danger btn-sm" onClick={() => onReject(a.approval_id)}><X size={11} /> Reject</button>
                    </div>
                  ) : (
                    <span className="dim">{a.decided_by || '—'}</span>
                  )}
                </td>
              </tr>
            ))}
            {approvals.length === 0 && <tr><td colSpan={8} className="empty">No approval records found.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function VerificationPage({ incidentId, history }) {
  const execs = history?.executions || [];
  return (
    <div className="card">
      <div className="card-title"><span>Simulated Recovery Executions &amp; Verification — Incident #{incidentId || '—'}</span></div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>UID</th><th>Scenario</th><th>Mode</th><th>Exec Status</th><th>Rollback</th><th>Summary</th><th>Started</th></tr></thead>
          <tbody>
            {execs.map((e) => (
              <tr key={e.rec_execution_id}>
                <td className="mono">{e.execution_uid}</td>
                <td><Badge value={e.scenario} /></td>
                <td><Badge value={e.execution_mode} /></td>
                <td><Badge value={e.status} /></td>
                <td><Badge value={e.rollback_outcome} /></td>
                <td className="muted" style={{ maxWidth: 340 }}>{e.result_summary}</td>
                <td className="dim">{fmtTime(e.started_at)}</td>
              </tr>
            ))}
            {execs.length === 0 && <tr><td colSpan={7} className="empty">No simulated executions for this incident yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AuditPage({ events, chainStatus, onVerifyChain }) {
  return (
    <div className="card">
      <div className="card-title">
        <span>Immutable Audit History ({events.length} recent events)</span>
        <div className="row">
          {chainStatus && (
            <Badge
              value={chainStatus.intact ? 'OK' : 'FAILED'}
              label={chainStatus.intact ? `SHA-256 Chain Intact (${chainStatus.checked_count})` : `Broken at #${chainStatus.first_broken_id}`}
            />
          )}
          <button className="btn btn-sm" onClick={onVerifyChain}><ShieldCheck size={12} /> Verify Chain</button>
        </div>
      </div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Event</th><th>Actor</th><th>Role</th><th>Entity</th><th>Outcome</th><th>Time</th></tr></thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.audit_id}>
                <td className="mono">#{e.audit_id}</td>
                <td className="mono">{e.event_type}</td>
                <td className="mono">{e.actor_id}</td>
                <td><Badge value={e.actor_role} /></td>
                <td className="mono dim">{e.entity_type}:{e.entity_id}</td>
                <td><Badge value={e.outcome} /></td>
                <td className="dim">{fmtTime(e.created_at)}</td>
              </tr>
            ))}
            {events.length === 0 && <tr><td colSpan={7} className="empty">No audit events loaded.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
