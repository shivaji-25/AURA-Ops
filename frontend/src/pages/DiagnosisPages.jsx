import React, { useMemo, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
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

const STATUS_COLORS = {
  PASSED: '#22c55e',
  FAILED: '#ef4444',
  INSUFFICIENT_EVIDENCE: '#f59e0b',
  NOT_EVALUATED: '#64748b',
};

export function InvariantsPage({
  invariants = [],
  evaluations = [],
  summary,
  userRole = 'VIEWER',
  busyActionKey = null,
  onEvaluateAll,
  onEvaluateOne,
  onNavigate,
}) {
  const [serviceFilter, setServiceFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [severityFilter, setSeverityFilter] = useState('ALL');
  const [sourceFilter, setSourceFilter] = useState('ALL');
  const [searchText, setSearchText] = useState('');
  const [detailItem, setDetailItem] = useState(null);

  const canEvaluate = ['OPERATOR', 'APPROVER', 'ADMIN', 'SYSTEM_AGENT'].includes(String(userRole).toUpperCase());

  const latestByCode = useMemo(() => {
    const map = {};
    (evaluations || []).forEach((ev) => {
      if (!map[ev.invariant_code]) map[ev.invariant_code] = ev;
    });
    return map;
  }, [evaluations]);

  const services = useMemo(
    () => Array.from(new Set(invariants.map((i) => i.primary_service))).sort(),
    [invariants],
  );

  const filtered = useMemo(() => {
    return invariants.filter((inv) => {
      const ev = latestByCode[inv.invariant_code];
      const st = ev ? ev.status : 'NOT_EVALUATED';
      const src = ev ? ev.source_type : 'NONE';
      if (serviceFilter !== 'ALL' && inv.primary_service !== serviceFilter) return false;
      if (statusFilter !== 'ALL' && st !== statusFilter) return false;
      if (severityFilter !== 'ALL' && inv.severity !== severityFilter) return false;
      if (sourceFilter !== 'ALL' && src !== sourceFilter) return false;
      if (searchText.trim()) {
        const q = searchText.trim().toLowerCase();
        if (
          !inv.invariant_code.toLowerCase().includes(q) &&
          !inv.name.toLowerCase().includes(q) &&
          !inv.primary_service.toLowerCase().includes(q)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [invariants, latestByCode, serviceFilter, statusFilter, severityFilter, sourceFilter, searchText]);

  const statusChartData = useMemo(() => {
    const counts = { PASSED: 0, FAILED: 0, INSUFFICIENT_EVIDENCE: 0, NOT_EVALUATED: 0 };
    invariants.forEach((inv) => {
      const st = latestByCode[inv.invariant_code]?.status || 'NOT_EVALUATED';
      counts[st] = (counts[st] || 0) + 1;
    });
    return Object.entries(counts)
      .filter(([, v]) => v > 0)
      .map(([name, value]) => ({ name, value }));
  }, [invariants, latestByCode]);

  const serviceChartData = useMemo(() => {
    const bySvc = {};
    invariants.forEach((inv) => {
      const svc = inv.primary_service;
      if (!bySvc[svc]) bySvc[svc] = { service: svc, total: 0, conclusive: 0 };
      bySvc[svc].total += 1;
      const st = latestByCode[inv.invariant_code]?.status;
      if (st === 'PASSED' || st === 'FAILED') bySvc[svc].conclusive += 1;
    });
    return Object.values(bySvc);
  }, [invariants, latestByCode]);

  const durationChartData = useMemo(() => {
    return invariants
      .map((inv) => ({
        code: inv.invariant_code,
        duration_ms: Number(latestByCode[inv.invariant_code]?.duration_ms || 0),
      }))
      .filter((d) => d.duration_ms > 0);
  }, [invariants, latestByCode]);

  const sourceChartData = useMemo(() => {
    const counts = {};
    (evaluations || []).slice(0, 50).forEach((ev) => {
      const k = ev.source_type || 'UNKNOWN';
      counts[k] = (counts[k] || 0) + 1;
    });
    return Object.entries(counts).map(([source, count]) => ({ source, count }));
  }, [evaluations]);

  return (
    <div>
      <div className="grid grid-4">
        <div className="card"><div className="card-title">Registered</div><div className="kpi-val">{summary?.total_registered ?? invariants.length}</div></div>
        <div className="card"><div className="card-title">Passed</div><div className="kpi-val" style={{ color: '#22c55e' }}>{summary?.passed ?? 0}</div></div>
        <div className="card"><div className="card-title">Failed</div><div className="kpi-val" style={{ color: '#ef4444' }}>{summary?.failed ?? 0}</div></div>
        <div className="card"><div className="card-title">Insufficient Evidence</div><div className="kpi-val" style={{ color: '#f59e0b' }}>{summary?.insufficient_evidence ?? 0}</div></div>
        <div className="card"><div className="card-title">Not Evaluated</div><div className="kpi-val" style={{ color: '#94a3b8' }}>{summary?.not_evaluated ?? 0}</div></div>
        <div className="card"><div className="card-title">Live Conclusive Coverage</div><div className="kpi-val">{summary?.conclusive_coverage_pct ?? 0}%</div></div>
        <div className="card"><div className="card-title">RO DB Views</div><div className="kpi-val" style={{ fontSize: 18 }}>{summary?.ro_evidence_enabled ? 'ENABLED' : 'DISABLED'}</div></div>
        <div className="card"><div className="card-title">Total Evaluations</div><div className="kpi-val">{summary?.total_evaluations ?? evaluations.length}</div></div>
      </div>

      <div className="grid grid-2 mt">
        <div className="card">
          <div className="card-title">Latest Invariant Status Distribution</div>
          <div style={{ width: '100%', height: 210 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie data={statusChartData} dataKey="value" nameKey="name" outerRadius={72} label>
                  {statusChartData.map((entry) => (
                    <Cell key={entry.name} fill={STATUS_COLORS[entry.name] || '#64748b'} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card">
          <div className="card-title">Invariants & Conclusive Coverage by Service</div>
          <div style={{ width: '100%', height: 210 }}>
            <ResponsiveContainer>
              <BarChart data={serviceChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="service" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="total" name="Registered" fill="#38bdf8" />
                <Bar dataKey="conclusive" name="Conclusive" fill="#22c55e" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {(durationChartData.length > 0 || sourceChartData.length > 0) && (
        <div className="grid grid-2 mt">
          <div className="card">
            <div className="card-title">Latest Evaluation Duration (ms)</div>
            <div style={{ width: '100%', height: 190 }}>
              <ResponsiveContainer>
                <BarChart data={durationChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="duration_ms" name="Duration (ms)" fill="#a855f7" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div className="card">
            <div className="card-title">Evidence Sources (Recent Evaluations)</div>
            <div style={{ width: '100%', height: 190 }}>
              <ResponsiveContainer>
                <BarChart data={sourceChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="source" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" name="Evaluations" fill="#f59e0b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      <div className="card mt">
        <div className="card-title">
          <span>Verified CineBook Behavioral Invariants (INV-01 – INV-11)</span>
          {canEvaluate ? (
            <button
              className="btn btn-primary btn-sm"
              disabled={Boolean(busyActionKey)}
              onClick={onEvaluateAll}
            >
              {busyActionKey === 'inv:all' ? 'Evaluating...' : 'Evaluate All (Read-Only)'}
            </button>
          ) : (
            <span className="dim" style={{ fontSize: 12 }}>Read-only ({userRole})</span>
          )}
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
          <input
            type="text"
            placeholder="Search ID, name, service..."
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            style={{ padding: '6px 10px', borderRadius: 6, border: '1px solid #334155', background: '#0f172a', color: '#e2e8f0' }}
          />
          <select value={serviceFilter} onChange={(e) => setServiceFilter(e.target.value)}>
            <option value="ALL">All Services</option>
            {services.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="ALL">All Statuses</option>
            <option value="PASSED">PASSED</option>
            <option value="FAILED">FAILED</option>
            <option value="INSUFFICIENT_EVIDENCE">INSUFFICIENT_EVIDENCE</option>
            <option value="NOT_EVALUATED">NOT_EVALUATED</option>
          </select>
          <select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
            <option value="ALL">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
            <option value="ALL">All Sources</option>
            <option value="RO_DB_VIEW">RO_DB_VIEW</option>
            <option value="LIVE_API">LIVE_API</option>
            <option value="FIXTURE">FIXTURE</option>
          </select>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Service</th>
                <th>Severity</th>
                <th>Source</th>
                <th>Latest Result</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((inv) => {
                const ev = latestByCode[inv.invariant_code];
                return (
                  <tr key={inv.invariant_code}>
                    <td className="mono" style={{ fontWeight: 700 }}>{inv.invariant_code}</td>
                    <td>{inv.name}</td>
                    <td className="mono">{inv.primary_service}</td>
                    <td><Badge value={inv.severity} /></td>
                    <td className="mono" style={{ fontSize: 12 }}>{ev?.source_type || inv.availability}</td>
                    <td>{ev ? <Badge value={ev.status} /> : <span className="dim">Not run</span>}</td>
                    <td style={{ display: 'flex', gap: 6 }}>
                      <button className="btn btn-sm" onClick={() => setDetailItem({ inv, ev })}>Details</button>
                      {canEvaluate && onEvaluateOne && (
                        <button
                          className="btn btn-primary btn-sm"
                          disabled={Boolean(busyActionKey)}
                          onClick={() => onEvaluateOne(inv.invariant_code)}
                        >
                          {busyActionKey === `inv:${inv.invariant_code}` ? 'Running...' : 'Run'}
                        </button>
                      )}
                      {ev?.incident_id && onNavigate && (
                        <button className="btn btn-sm" onClick={() => onNavigate('rca', ev.incident_id)}>RCA #{ev.incident_id}</button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {detailItem && (
        <div className="card mt" style={{ borderColor: '#38bdf8' }}>
          <div className="card-title">
            <span>{detailItem.inv.invariant_code} — {detailItem.inv.name}</span>
            <button className="btn btn-sm" onClick={() => setDetailItem(null)}>Close</button>
          </div>
          <p className="dim" style={{ marginBottom: 8 }}>{detailItem.inv.description}</p>
          <div className="grid grid-2">
            <div>
              <strong>Expected Condition:</strong>
              <div className="mono" style={{ fontSize: 12, marginTop: 4 }}>
                {detailItem.ev?.expected_condition || JSON.stringify(detailItem.inv.conditions)}
              </div>
            </div>
            <div>
              <strong>Latest Observation & Explanation:</strong>
              <div style={{ fontSize: 13, marginTop: 4 }}>
                {detailItem.ev ? (
                  <>
                    <div><Badge value={detailItem.ev.status} /> ({detailItem.ev.data_quality}, {detailItem.ev.duration_ms} ms)</div>
                    <div style={{ marginTop: 4 }}>{detailItem.ev.observed_summary}</div>
                    <div className="dim" style={{ marginTop: 4 }}>{detailItem.ev.explanation}</div>
                  </>
                ) : (
                  <span className="dim">No evaluation recorded yet.</span>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
