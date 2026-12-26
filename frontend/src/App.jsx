import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity, AlertTriangle, CheckSquare, Cpu, FileSearch, GitBranch,
  History, LayoutDashboard, LogOut, RefreshCw, ShieldCheck, Users, Wrench, Zap,
} from 'lucide-react';
import { api, setUnauthorizedHandler } from './services/api';
import { Badge } from './components/Badge';
import { LoginPage } from './pages/LoginPage';
import { UsersPage } from './pages/UsersPage';
import { AnomaliesPage, IncidentsPage, OverviewPage } from './pages/MonitoringPages';
import { ServiceHealthPage } from './pages/ServiceHealthPage';
import { DiagnosticsPage, EvidencePage, InvariantsPage, RcaPage } from './pages/DiagnosisPages';
import { ApprovalsPage, AuditPage, RecommendationsPage, VerificationPage } from './pages/RemediationPages';

const NAV = [
  { group: 'Monitoring', items: [
    { id: 'overview', label: 'System Overview', icon: LayoutDashboard },
    { id: 'services', label: 'Service Health', icon: Cpu },
    { id: 'incidents', label: 'Incident Monitoring', icon: AlertTriangle },
    { id: 'anomalies', label: 'Anomaly Timeline', icon: Activity },
  ]},
  { group: 'Intelligent Diagnosis', items: [
    { id: 'rca', label: 'Root-Cause Analysis', icon: GitBranch },
    { id: 'evidence', label: 'Evidence Explorer', icon: FileSearch },
    { id: 'diagnostics', label: 'Active Diagnostics', icon: Zap },
    { id: 'invariants', label: 'Behavioral Validation', icon: ShieldCheck },
  ]},
  { group: 'Recovery Management', items: [
    { id: 'recommendations', label: 'Recommendations', icon: Wrench },
    { id: 'approvals', label: 'Approval Center', icon: CheckSquare },
    { id: 'verification', label: 'Recovery Verification', icon: CheckSquare },
    { id: 'audit', label: 'Audit History', icon: History },
  ]},
  { group: 'Administration', adminOnly: true, items: [
    { id: 'users', label: 'User Management', icon: Users },
  ]},
];

export default function App() {
  const [user, setUser] = useState(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [page, setPage] = useState('overview');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selectedIncidentId, setSelectedIncidentId] = useState(10);
  const [overviewService, setOverviewService] = useState('api-gateway');
  const [overviewWindow, setOverviewWindow] = useState(15);
  const [svcWindow, setSvcWindow] = useState(15);
  const [selectedServiceDetail, setSelectedServiceDetail] = useState(null);
  const [serviceDetailLoading, setServiceDetailLoading] = useState(false);
  const detailAbortRef = useRef(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [busyActionKey, setBusyActionKey] = useState(null);
  const refreshInFlightRef = useRef(false);
  const actionInFlightRef = useRef(new Set());
  const [data, setData] = useState({
    services: [], servicesHealthSummary: null, graph: null, incidents: [], incidentsTotal: 0, anomalies: [], anomaliesTotal: 0, models: [],
    invariants: [], invariantsSummary: null, invariantEvaluations: [], telemetryOverview: null, healthStatus: null,
    probes: [], diagHistory: [], diagDetail: null, rcaLatest: null, evidence: [],
    remediationActions: [], recommendations: [], approvals: [], remediationHistory: null,
    auditEvents: [], chainStatus: null, users: [],
  });

  // Redirect cleanly to Login on any 401 (prevents repeated 401 loops).
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
      setError('Session expired. Please sign in again.');
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  // Probe existing cookie session once on initial mount.
  useEffect(() => {
    let active = true;
    api.me()
      .then((u) => { if (active) setUser(u); })
      .catch(() => { if (active) setUser(null); })
      .finally(() => { if (active) setAuthChecked(true); });
    return () => { active = false; };
  }, []);

  const loadAll = useCallback(async (targetPage = page) => {
    if (!user || refreshInFlightRef.current) return;
    refreshInFlightRef.current = true;
    setError('');
    try {
      const patch = {};
      if (targetPage === 'overview') {
        const [svcs, incs, anoms, invSum, invEvals, aprs, telOv, hlth] = await Promise.all([
          api.services().catch(() => ({ items: [] })),
          api.incidents(10).catch(() => ({ items: [], total: 0 })),
          api.anomalies(10).catch(() => ({ items: [], total: 0 })),
          api.invariantsSummary().catch(() => null),
          api.invariantEvaluations(20).catch(() => []),
          api.approvals(20).catch(() => []),
          api.telemetryOverview(overviewService, overviewWindow).catch(() => null),
          api.healthReady().catch(() => null),
        ]);
        patch.services = Array.isArray(svcs) ? svcs : (svcs?.items || []);
        patch.incidents = Array.isArray(incs) ? incs : (incs?.items || []);
        patch.incidentsTotal = typeof incs?.total === 'number' ? incs.total : patch.incidents.length;
        patch.anomalies = Array.isArray(anoms) ? anoms : (anoms?.items || []);
        patch.anomaliesTotal = typeof anoms?.total === 'number' ? anoms.total : patch.anomalies.length;
        patch.invariantsSummary = invSum;
        patch.invariantEvaluations = Array.isArray(invEvals) ? invEvals : [];
        patch.approvals = Array.isArray(aprs) ? aprs : [];
        patch.telemetryOverview = telOv;
        patch.healthStatus = hlth;
      } else if (targetPage === 'services') {
        const [svcs, sum, graph] = await Promise.all([
          api.services().catch(() => ({ items: [] })),
          api.servicesHealthSummary().catch(() => null),
          api.serviceGraph().catch(() => null),
        ]);
        patch.services = Array.isArray(svcs) ? svcs : (svcs?.items || []);
        patch.servicesHealthSummary = sum;
        patch.graph = graph;
      } else if (targetPage === 'invariants') {
        const [invs, invSum, invEvals] = await Promise.all([
          api.invariants().catch(() => []),
          api.invariantsSummary().catch(() => null),
          api.invariantEvaluations(50).catch(() => []),
        ]);
        patch.invariants = Array.isArray(invs) ? invs : [];
        patch.invariantsSummary = invSum;
        patch.invariantEvaluations = Array.isArray(invEvals) ? invEvals : [];
      } else if (targetPage === 'users' && user.role === 'ADMIN') {
        const userList = await api.users().catch(() => []);
        patch.users = Array.isArray(userList) ? userList : [];
      } else if (targetPage === 'audit') {
        const aud = await api.auditEvents(50).catch(() => ({ items: [] }));
        patch.auditEvents = Array.isArray(aud) ? aud : (aud?.items || []);
      } else {
        const [
          svcs, graph, incs, anoms, models, invs, invSum, invEvals,
          probes, remActs, recs, aprs, aud, userList,
        ] = await Promise.all([
          api.services().catch(() => ({ items: [] })),
          api.serviceGraph().catch(() => null),
          api.incidents(50).catch(() => ({ items: [] })),
          api.anomalies(50).catch(() => ({ items: [] })),
          api.detectionModels().catch(() => ({ models: [] })),
          api.invariants().catch(() => []),
          api.invariantsSummary().catch(() => null),
          api.invariantEvaluations(50).catch(() => []),
          api.probes().catch(() => ({ probes: [] })),
          api.remediationActions().catch(() => []),
          api.recommendations(50).catch(() => []),
          api.approvals(50).catch(() => []),
          api.auditEvents(50).catch(() => ({ items: [] })),
          user.role === 'ADMIN' ? api.users().catch(() => []) : Promise.resolve([]),
        ]);

        const incList = Array.isArray(incs) ? incs : (incs?.items || []);
        const targetId = selectedIncidentId || incList[0]?.incident_id || 10;

        const [rcaLatest, evidence, diagHistory, remediationHistory] = await Promise.all([
          api.rcaLatest(targetId).catch(() => null),
          api.incidentEvidence(targetId).catch(() => ({ items: [] })),
          api.diagnosticHistory(targetId).catch(() => []),
          api.remediationHistory(targetId).catch(() => null),
        ]);

        let diagDetail = null;
        if (Array.isArray(diagHistory) && diagHistory[0]?.session_id) {
          diagDetail = await api.diagnosticSession(diagHistory[0].session_id).catch(() => null);
        }

        Object.assign(patch, {
          services: Array.isArray(svcs) ? svcs : (svcs?.items || []),
          graph,
          incidents: incList,
          incidentsTotal: typeof incs?.total === 'number' ? incs.total : incList.length,
          anomalies: Array.isArray(anoms) ? anoms : (anoms?.items || []),
          anomaliesTotal: typeof anoms?.total === 'number' ? anoms.total : (Array.isArray(anoms) ? anoms.length : 0),
          models: Array.isArray(models) ? models : (models?.models || []),
          invariants: Array.isArray(invs) ? invs : [],
          invariantsSummary: invSum,
          invariantEvaluations: Array.isArray(invEvals) ? invEvals : [],
          probes: probes?.probes || (Array.isArray(probes) ? probes : []),
          diagHistory: Array.isArray(diagHistory) ? diagHistory : [],
          diagDetail,
          rcaLatest,
          evidence: Array.isArray(evidence) ? evidence : (evidence?.items || []),
          remediationActions: Array.isArray(remActs) ? remActs : [],
          recommendations: Array.isArray(recs) ? recs : [],
          approvals: Array.isArray(aprs) ? aprs : [],
          remediationHistory,
          auditEvents: Array.isArray(aud) ? aud : (aud?.items || []),
          chainStatus: null,
          users: Array.isArray(userList) ? userList : [],
        });
      }
      setData((prev) => ({ ...prev, ...patch }));
      setLastUpdated(new Date().toISOString());
    } catch (e) {
      setError(e.message || 'Failed to reach AURA-Ops backend.');
    } finally {
      refreshInFlightRef.current = false;
    }
  }, [user, selectedIncidentId, page, overviewService, overviewWindow]);

  useEffect(() => {
    if (!user) return undefined;
    loadAll(page);
    if (!autoRefresh) return undefined;
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') loadAll(page);
    }, 30000);
    return () => clearInterval(timer);
  }, [user, page, autoRefresh, loadAll]);

  const loadServiceDetail = async (serviceId, win = svcWindow) => {
    if (detailAbortRef.current) detailAbortRef.current.abort();
    const ctrl = new AbortController();
    detailAbortRef.current = ctrl;
    setServiceDetailLoading(true);
    try {
      const res = await api.serviceDetails(serviceId, win, { signal: ctrl.signal });
      setSelectedServiceDetail(res);
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message || 'Failed to load service details.');
    } finally {
      if (detailAbortRef.current === ctrl) setServiceDetailLoading(false);
    }
  };

  const handleLogin = async (identifier, password) => {
    const profile = await api.login(identifier, password);
    setError('');
    setNotice('');
    setPage('overview');
    setUser(profile);
  };

  const handleLogout = async () => {
    await api.logout();
    setUser(null);
    setPage('overview');
    setNotice('');
    setError('');
  };

  const act = async (fn, msg, actionKey = 'default') => {
    if (actionInFlightRef.current.has(actionKey)) return;
    actionInFlightRef.current.add(actionKey);
    setBusyActionKey(actionKey);
    setError('');
    setNotice('');
    try {
      await fn();
      setNotice(msg);
      await loadAll(page);
    } catch (e) {
      setError(e.message || 'Action failed.');
    } finally {
      actionInFlightRef.current.delete(actionKey);
      setBusyActionKey(null);
    }
  };

  if (!authChecked) {
    return <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>Checking session...</div>;
  }

  if (!user) {
    return <LoginPage onLogin={handleLogin} />;
  }

  const visibleNav = NAV.filter((g) => !g.adminOnly || user.role === 'ADMIN');
  const currentLabel = visibleNav.flatMap((g) => g.items).find((i) => i.id === page)?.label || 'AURA-Ops';

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-dot" />
          <div>
            <div className="brand-title">AURA-Ops</div>
            <div className="brand-sub">Self-Healing Cloud AIOps</div>
          </div>
        </div>
        {visibleNav.map((group) => (
          <div key={group.group}>
            <div className="nav-group">{group.group}</div>
            {group.items.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  className={`nav-item ${page === item.id ? 'active' : ''}`}
                  onClick={() => setPage(item.id)}
                >
                  <Icon size={15} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        ))}
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-title">{currentLabel}</div>
          <div className="topbar-right">
            <span className="sim-pill">SIMULATION_ONLY</span>
            <span className="mono dim">{user.username}</span>
            <Badge value={user.role} />
            <button className="btn btn-sm" onClick={loadAll}><RefreshCw size={12} /> Refresh</button>
            <button className="btn btn-danger btn-sm" onClick={handleLogout}><LogOut size={12} /> Logout</button>
          </div>
        </header>

        <main className="content">
          {error && <div className="banner-err">{error}</div>}
          {notice && <div className="banner-info">{notice}</div>}

          {page === 'overview' && (
            <OverviewPage
              data={data}
              user={user}
              overviewService={overviewService}
              overviewWindow={overviewWindow}
              autoRefresh={autoRefresh}
              lastUpdated={lastUpdated}
              onServiceChange={setOverviewService}
              onWindowChange={setOverviewWindow}
              onToggleAutoRefresh={() => setAutoRefresh((v) => !v)}
              onRefresh={() => loadAll('overview')}
              onNavigate={setPage}
              onLogout={handleLogout}
            />
          )}
          {page === 'services' && (
            <ServiceHealthPage
              services={data.services}
              healthSummary={data.servicesHealthSummary}
              graph={data.graph}
              selectedDetail={selectedServiceDetail}
              detailLoading={serviceDetailLoading}
              windowMinutes={svcWindow}
              autoRefresh={autoRefresh}
              lastUpdated={lastUpdated}
              onWindowChange={(w) => {
                setSvcWindow(w);
                if (selectedServiceDetail?.service?.service_id) loadServiceDetail(selectedServiceDetail.service.service_id, w);
              }}
              onToggleAutoRefresh={() => setAutoRefresh((v) => !v)}
              onRefresh={() => loadAll('services')}
              onSelectService={(id) => loadServiceDetail(id, svcWindow)}
              onCloseDetail={() => setSelectedServiceDetail(null)}
              onNavigate={setPage}
            />
          )}
          {page === 'incidents' && (
            <IncidentsPage
              incidents={data.incidents}
              selectedIncidentId={selectedIncidentId}
              onSelectIncident={(id) => { setSelectedIncidentId(id); setPage('rca'); }}
            />
          )}
          {page === 'anomalies' && <AnomaliesPage anomalies={data.anomalies} models={data.models} />}
          {page === 'rca' && (
            <RcaPage
              incidentId={selectedIncidentId}
              rcaLatest={data.rcaLatest}
              onAnalyze={() => act(() => api.rcaAnalyze(selectedIncidentId), `RCA executed for incident #${selectedIncidentId}.`)}
            />
          )}
          {page === 'evidence' && <EvidencePage incidentId={selectedIncidentId} evidence={data.evidence} />}
          {page === 'diagnostics' && (
            <DiagnosticsPage
              incidentId={selectedIncidentId}
              probes={data.probes}
              diagHistory={data.diagHistory}
              diagDetail={data.diagDetail}
            />
          )}
          {page === 'invariants' && (
            <InvariantsPage
              invariants={data.invariants}
              evaluations={data.invariantEvaluations}
              summary={data.invariantsSummary}
              userRole={user?.role || 'VIEWER'}
              busyActionKey={busyActionKey}
              onEvaluateAll={() => act(() => api.evaluateAllInvariants(), 'Evaluated all 11 invariants (read-only).', 'inv:all')}
              onEvaluateOne={(code) => act(() => api.evaluateInvariant(code), `Evaluated ${code} (read-only).`, `inv:${code}`)}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                setPage(targetPage);
              }}
            />
          )}
          {page === 'recommendations' && (
            <RecommendationsPage
              recommendations={data.recommendations}
              actions={data.remediationActions}
              onSimulate={(id) => act(() => api.simulate(id, 'SIMULATED_SUCCESS'), `Simulated recommendation #${id} (SIMULATION_ONLY).`)}
            />
          )}
          {page === 'approvals' && (
            <ApprovalsPage
              approvals={data.approvals}
              onApprove={(id) => act(() => api.approve(id, 'Approved via dashboard'), `Approval #${id} approved.`)}
              onReject={(id) => act(() => api.reject(id, 'Rejected via dashboard'), `Approval #${id} rejected.`)}
            />
          )}
          {page === 'verification' && <VerificationPage incidentId={selectedIncidentId} history={data.remediationHistory} />}
          {page === 'audit' && (
            <AuditPage
              events={data.auditEvents}
              chainStatus={data.chainStatus}
              onVerifyChain={async () => {
                try {
                  const res = await api.verifyAuditChain();
                  setData((d) => ({ ...d, chainStatus: res }));
                } catch (e) { setError(e.message); }
              }}
            />
          )}
          {page === 'users' && user.role === 'ADMIN' && (
            <UsersPage
              users={data.users}
              currentUsername={user.username}
              onCreateUser={(payload) => act(() => api.createUser(payload), `User '${payload.username}' created.`)}
              onUpdateUser={(id, payload) => act(() => api.updateUser(id, payload), `User #${id} updated.`)}
            />
          )}
        </main>
      </div>
    </div>
  );
}
