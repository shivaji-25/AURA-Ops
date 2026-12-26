import React from 'react';
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import { Badge, fmtTime } from '../components/Badge';

export function RcaPage({ incidentId, rcaLatest, onAnalyze }) {
  const candidates = rcaLatest?.candidates || [];
  const analysis = rcaLatest?.analysis;
  return (
    <div>
      <div className="card">
        <div className="card-title">
          <span>Root-Cause Analysis — Incident #{incidentId || '—'}</span>
          {incidentId && <button className="btn btn-primary btn-sm" onClick={onAnalyze}>Run RCA Analysis</button>}
        </div>
        {analysis ? (
          <div className="row" style={{ gap: 16 }}>
            <span className="mono">Analysis: {analysis.analysis_id}</span>
            <Badge value={analysis.analysis_status} />
            <span className="dim">Ranker: {analysis.ranking_version}</span>
            <span className="dim">Graph: {analysis.graph_version}</span>
          </div>
        ) : (
          <div className="dim">No RCA analysis loaded for this incident yet.</div>
        )}
      </div>

      <div className="card mt">
        <div className="card-title"><span>Ranked Root-Cause Candidates (Heuristic Scores — Not Calibrated Probabilities)</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Rank</th><th>Cause Code</th><th>Service</th><th>Score</th><th>Hop Dist.</th><th>Explanation</th></tr></thead>
            <tbody>
              {candidates.map((c) => (
                <tr key={c.candidate_id || `${c.rank_position}-${c.cause_code}`}>
                  <td className="mono">#{c.rank_position}</td>
                  <td className="mono" style={{ fontWeight: 600 }}>{c.cause_code}</td>
                  <td className="mono">{c.service_name || c.service_id}</td>
                  <td className="mono">{Number(c.raw_score ?? c.ranking_score ?? 0).toFixed(4)}</td>
                  <td className="mono">{c.hop_distance ?? '—'}</td>
                  <td className="muted">{c.description || c.summary || '—'}</td>
                </tr>
              ))}
              {candidates.length === 0 && <tr><td colSpan={6} className="empty">No candidates available.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function EvidencePage({ incidentId, evidence }) {
  return (
    <div className="card">
      <div className="card-title"><span>Evidence Explorer — Incident #{incidentId || '—'} ({evidence.length} items)</span></div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Source</th><th>Stance</th><th>System</th><th>Quality</th><th>Summary (Redacted)</th><th>Observed</th></tr></thead>
          <tbody>
            {evidence.map((e) => (
              <tr key={e.evidence_id}>
                <td className="mono">#{e.evidence_id}</td>
                <td><Badge value={e.source_type} /></td>
                <td><Badge value={e.stance} /></td>
                <td className="mono">{e.external_system}</td>
                <td><Badge value={e.data_quality_status} /></td>
                <td>{e.summary_redacted}</td>
                <td className="dim">{fmtTime(e.observed_at)}</td>
              </tr>
            ))}
            {evidence.length === 0 && <tr><td colSpan={7} className="empty">No evidence items for selected incident.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function DiagnosticsPage({ incidentId, probes, diagHistory, diagDetail }) {
  const execs = diagDetail?.executions || [];
  const sess = diagDetail?.session;
  const chartData = sess
    ? [
        { step: 'Initial', entropy: Number(sess.initial_entropy_bits) },
        ...execs.map((e, idx) => ({
          step: `Q${idx + 1}: ${e.probe_code.replace('probe_', '')}`,
          entropy: Number(e.entropy_after_bits),
        })),
      ]
    : [];

  return (
    <div>
      <div className="grid grid-2">
        <div className="card">
          <div className="card-title"><span>Shannon Entropy Reduction — Incident #{incidentId || '—'}</span>{sess && <Badge value={sess.belief_provenance} />}</div>
          {chartData.length > 0 ? (
            <div style={{ height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
                  <XAxis dataKey="step" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} domain={['auto', 'auto']} />
                  <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid rgba(148,163,184,0.2)' }} />
                  <Line type="monotone" dataKey="entropy" stroke="#38bdf8" strokeWidth={2.5} dot={{ r: 4 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="empty">No active diagnostic session executed for Incident #{incidentId || '—'}.</div>
          )}
        </div>

        <div className="card">
          <div className="card-title"><span>Recent Diagnostic Sessions ({diagHistory.length})</span></div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Session</th><th>Init H</th><th>Final H</th><th>ΔH (bits)</th><th>Stopping</th></tr></thead>
              <tbody>
                {diagHistory.map((d) => (
                  <tr key={d.session_id}>
                    <td className="mono">{d.session_id}</td>
                    <td className="mono">{Number(d.initial_entropy_bits).toFixed(4)}</td>
                    <td className="mono">{Number(d.final_entropy_bits).toFixed(4)}</td>
                    <td className="mono" style={{ color: '#22c55e' }}>{Number(d.entropy_reduction_bits).toFixed(4)}</td>
                    <td><Badge value={d.stopping_reason} /></td>
                  </tr>
                ))}
                {diagHistory.length === 0 && <tr><td colSpan={5} className="empty">No sessions yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="card mt">
        <div className="card-title"><span>Registered Read-Only Diagnostic Probes ({probes.length})</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Probe Code</th><th>Kind</th><th>Adapter</th><th>Est. Cost</th><th>Cooldown</th><th>Purpose</th></tr></thead>
            <tbody>
              {probes.map((p) => (
                <tr key={p.probe_code}>
                  <td className="mono">{p.probe_code}</td>
                  <td><Badge value={p.probe_kind} /></td>
                  <td className="mono">{p.adapter_type}</td>
                  <td className="mono">{p.estimated_cost}</td>
                  <td className="mono">{p.cooldown_sec}s</td>
                  <td className="muted">{p.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function InvariantsPage({ invariants, evaluations, summary, onEvaluateAll }) {
  const latestByCode = {};
  (evaluations || []).forEach((ev) => {
    if (!latestByCode[ev.invariant_code]) latestByCode[ev.invariant_code] = ev;
  });

  return (
    <div>
      <div className="grid grid-4">
        <div className="card"><div className="card-title">Registered</div><div className="kpi-val">{summary?.total_registered ?? invariants.length}</div></div>
        <div className="card"><div className="card-title">Passed</div><div className="kpi-val" style={{ color: '#22c55e' }}>{summary?.passed ?? 0}</div></div>
        <div className="card"><div className="card-title">Failed</div><div className="kpi-val" style={{ color: '#ef4444' }}>{summary?.failed ?? 0}</div></div>
        <div className="card"><div className="card-title">Insufficient Evidence</div><div className="kpi-val" style={{ color: '#f59e0b' }}>{summary?.insufficient_evidence ?? 0}</div></div>
      </div>

      <div className="card mt">
        <div className="card-title">
          <span>Verified CineBook Behavioral Invariants (INV-01 – INV-11)</span>
          <button className="btn btn-primary btn-sm" onClick={onEvaluateAll}>Evaluate All (Read-Only)</button>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Name</th><th>Service</th><th>Availability</th><th>Latest Result</th><th>Baseline Defect</th></tr></thead>
            <tbody>
              {invariants.map((inv) => {
                const ev = latestByCode[inv.invariant_code];
                return (
                  <tr key={inv.invariant_code}>
                    <td className="mono" style={{ fontWeight: 700 }}>{inv.invariant_code}</td>
                    <td>{inv.name}</td>
                    <td className="mono">{inv.primary_service}</td>
                    <td><Badge value={inv.availability} /></td>
                    <td>{ev ? <Badge value={ev.status} /> : <span className="dim">Not run</span>}</td>
                    <td>{inv.is_baseline_known_defect ? <Badge value="HIGH" label="BASELINE_KNOWN" /> : <span className="dim">No</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
