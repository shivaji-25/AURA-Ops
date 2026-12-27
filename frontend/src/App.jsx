import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity, AlertTriangle, CheckSquare, Cpu, FileSearch, GitBranch,
  History, LayoutDashboard, LogOut, RefreshCw, ShieldCheck, Users, Wrench, Zap,
} from 'lucide-react';
import { api, setUnauthorizedHandler } from './services/api';
import { Badge } from './components/Badge';
import { LiveHealthToasts } from './components/LiveHealthToasts';
import { NotificationBell } from './components/NotificationBell';
import { useLiveHealth } from './hooks/useLiveHealth';
import { useOverviewData } from './hooks/useOverviewData';
import { useIncidentsData } from './hooks/useIncidentsData';
import { useAnomaliesData } from './hooks/useAnomaliesData';
import { useRcaData } from './hooks/useRcaData';
import { useEvidenceData } from './hooks/useEvidenceData';
import { useDiagnosticsData } from './hooks/useDiagnosticsData';
import { useInvariantsData } from './hooks/useInvariantsData';
import { useRecommendationsData } from './hooks/useRecommendationsData';
import { useApprovalsData } from './hooks/useApprovalsData';
import { useVerificationData } from './hooks/useVerificationData';
import { useAuditData } from './hooks/useAuditData';
import { LoginPage } from './pages/LoginPage';
import { UsersPage } from './pages/UsersPage';
import { OverviewPage } from './pages/MonitoringPages';
import { IncidentMonitoringPage } from './pages/IncidentMonitoringPage';
import { AnomalyTimelinePage } from './pages/AnomalyTimelinePage';
import { RcaDashboardPage } from './pages/RcaDashboardPage';
import { EvidenceExplorerPage } from './pages/EvidenceExplorerPage';
import { ActiveDiagnosticsPage } from './pages/ActiveDiagnosticsPage';
import { BehavioralValidationPage } from './pages/BehavioralValidationPage';
import { RecommendationsSimplifiedPage } from './pages/RecommendationsSimplifiedPage';
import { ApprovalCenterPage } from './pages/ApprovalCenterPage';
import { RecoveryVerificationPage } from './pages/RecoveryVerificationPage';
import { AuditHistoryPage } from './pages/AuditHistoryPage';
import { ServiceHealthPage } from './pages/ServiceHealthPage';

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
  { group: 'Administration', items: [
    { id: 'users', label: 'User Management', icon: Users },
  ]},
];

const ROLE_MODULES = {
  VIEWER: new Set(['overview', 'services', 'incidents', 'anomalies', 'rca', 'evidence', 'invariants']),
  OPERATOR: new Set([
    'overview', 'services', 'incidents', 'anomalies', 'rca', 'evidence',
    'diagnostics', 'invariants', 'recommendations', 'approvals', 'verification',
  ]),
  APPROVER: new Set(['incidents', 'rca', 'evidence', 'invariants', 'recommendations', 'approvals', 'verification']),
  ADMIN: new Set([
    'overview', 'services', 'incidents', 'anomalies', 'rca', 'evidence',
    'invariants', 'recommendations', 'approvals', 'verification', 'audit', 'users',
  ]),
};

function canAccessModule(role, moduleId) {
  const allowed = ROLE_MODULES[String(role || '').toUpperCase()];
  return Boolean(allowed && allowed.has(moduleId));
}

function defaultLandingPage(role) {
  const r = String(role || '').toUpperCase();
  if (r === 'OPERATOR') return 'incidents';
  if (r === 'APPROVER') return 'approvals';
  return 'overview';
}

const INITIAL_DATA = {
  services: [], servicesHealthSummary: null, graph: null, incidents: [], incidentsTotal: 0, anomalies: [], anomaliesTotal: 0, models: [],
  invariants: [], invariantsSummary: null, invariantEvaluations: [], telemetryOverview: null, healthStatus: null,
  probes: [], diagHistory: [], diagDetail: null, rcaLatest: null, evidence: [],
  remediationActions: [], recommendations: [], approvals: [], remediationHistory: null,
  auditEvents: [], chainStatus: null, users: [],
};

export default function App() {
  const [user, setUser] = useState(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [page, setPage] = useState('overview');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selectedIncidentId, setSelectedIncidentId] = useState(null);
  const selectedIncidentIdRef = useRef(selectedIncidentId);
  selectedIncidentIdRef.current = selectedIncidentId;
  const [selectedIncidentDetail, setSelectedIncidentDetail] = useState(null);
  const [incidentDetailLoading, setIncidentDetailLoading] = useState(false);
  const [incidentTelemetry, setIncidentTelemetry] = useState(null);
  const [incidentTelemetryLoading, setIncidentTelemetryLoading] = useState(false);
  const incDetailAbortRef = useRef(null);
  const incTelAbortRef = useRef(null);
  const [incidentFilters, setIncidentFilters] = useState({
    status: 'ALL', severity: 'ALL', primary_service_id: '', source: 'ALL', q: '', range: 'ALL',
    custom_start: '', custom_end: '', operational_only: true, sort_by: 'started_at', sort_dir: 'desc', limit: 25, offset: 0,
  });
  const [anomalyFilters, setAnomalyFilters] = useState({
    service_id: '', severity: 'ALL', detector_name: 'ALL', signal_type: 'ALL',
    has_incident: '', q: '', range: 'ALL', custom_start: '', custom_end: '',
    sort_by: 'detected_at', sort_dir: 'desc', limit: 25, offset: 0,
  });
  const [rcaFilters, setRcaFilters] = useState({
    q: '', service_id: '', severity: 'ALL', status: 'ALL', operational_only: true, limit: 15, offset: 0,
  });
  const [rcaVersionOverride, setRcaVersionOverride] = useState(null);
  const [evidenceFilters, setEvidenceFilters] = useState({
    q: '', incident_id: '', service_id: '', source_type: 'ALL', external_system: 'ALL',
    stance: 'ALL', data_quality_status: 'ALL', trace_id: '', range: 'ALL',
    operational_only: true, sort_by: 'observed_at', sort_dir: 'desc', limit: 25, offset: 0,
  });
  const [selectedEvidenceDetail, setSelectedEvidenceDetail] = useState(null);
  const [evidenceDetailLoading, setEvidenceDetailLoading] = useState(false);
  const [traceCorrelation, setTraceCorrelation] = useState(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const evDetailAbortRef = useRef(null);
  const traceAbortRef = useRef(null);
  const [tlService, setTlService] = useState('api-gateway');
  const [tlMetric, setTlMetric] = useState('http_latency_p95');
  const [tlWindow, setTlWindow] = useState(60);
  const [selectedAnomalyDetail, setSelectedAnomalyDetail] = useState(null);
  const [anomalyDetailLoading, setAnomalyDetailLoading] = useState(false);
  const anomDetailAbortRef = useRef(null);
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
  const [data, setData] = useState(INITIAL_DATA);

  const clearSessionState = useCallback(() => {
    [incDetailAbortRef, incTelAbortRef, evDetailAbortRef, traceAbortRef, anomDetailAbortRef, detailAbortRef].forEach((ref) => {
      if (ref.current) {
        ref.current.abort();
        ref.current = null;
      }
    });
    setData(INITIAL_DATA);
    setSelectedIncidentId(null);
    setSelectedIncidentDetail(null);
    setIncidentTelemetry(null);
    setSelectedEvidenceDetail(null);
    setTraceCorrelation(null);
    setSelectedAnomalyDetail(null);
    setSelectedServiceDetail(null);
    setRcaVersionOverride(null);
  }, []);

  // Redirect cleanly to Login on any 401 (prevents repeated 401 loops).
  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearSessionState();
      setUser(null);
      setError('Session expired. Please sign in again.');
    });
    return () => setUnauthorizedHandler(null);
  }, [clearSessionState]);

  // Single shared lightweight real-time health monitor poller (3s interval).
  const liveHealth = useLiveHealth({
    enabled: Boolean(user) && autoRefresh && canAccessModule(user?.role, 'services'),
    intervalMs: 3000,
  });

  // Decoupled tiered polling for System Overview (summary/activity 10s, metrics 15s, Loki errors 30s cached).
  const overviewData = useOverviewData({
    enabled: Boolean(user) && page === 'overview' && autoRefresh && canAccessModule(user?.role, 'overview'),
    service: overviewService,
    windowMinutes: overviewWindow,
  });

  // Compute start_utc / end_utc query params from selected Incident Monitoring date range preset.
  const incidentQueryParams = React.useMemo(() => {
    const { range, custom_start, custom_end, ...rest } = incidentFilters;
    if (range === 'custom') {
      const out = { ...rest };
      if (custom_start) out.start_utc = new Date(custom_start).toISOString();
      if (custom_end) out.end_utc = new Date(custom_end).toISOString();
      return out;
    }
    const mins = { '15m': 15, '1h': 60, '6h': 360, '24h': 1440, '7d': 10080 }[range];
    if (mins) {
      return { ...rest, start_utc: new Date(Date.now() - mins * 60 * 1000).toISOString() };
    }
    return rest;
  }, [incidentFilters]);

  // Decoupled lightweight polling for Module 03 Incident Monitoring (list 5s, summary/charts 15s).
  const incidentsData = useIncidentsData({
    enabled: Boolean(user) && page === 'incidents' && autoRefresh && canAccessModule(user?.role, 'incidents'),
    filters: incidentQueryParams,
  });

  const anomalyQueryParams = React.useMemo(() => {
    const { range, custom_start, custom_end, ...rest } = anomalyFilters;
    if (range === 'custom') {
      const out = { ...rest };
      if (custom_start) out.from_utc = new Date(custom_start).toISOString();
      if (custom_end) out.to_utc = new Date(custom_end).toISOString();
      return out;
    }
    const mins = { '15m': 15, '30m': 30, '1h': 60, '6h': 360, '24h': 1440, '7d': 10080 }[range];
    if (mins) return { ...rest, from_utc: new Date(Date.now() - mins * 60 * 1000).toISOString() };
    return rest;
  }, [anomalyFilters]);

  // Decoupled polling for Module 04 Anomaly Timeline (list/analytics 5s, timeline 15s; no models/status polling).
  const anomaliesData = useAnomaliesData({
    enabled: Boolean(user) && page === 'anomalies' && autoRefresh && canAccessModule(user?.role, 'anomalies'),
    filters: anomalyQueryParams,
    timelineService: tlService,
    timelineMetric: tlMetric,
    timelineWindow: tlWindow,
  });

  // Decoupled race-safe polling for Module 05 Root-Cause Analysis (10s read-only; never auto-analyzes).
  const rcaData = useRcaData({
    enabled: Boolean(user) && page === 'rca' && canAccessModule(user?.role, 'rca'),
    filters: rcaFilters,
    selectedIncidentId,
    onAutoSelect: (incId) => setSelectedIncidentId(incId),
  });

  const evidenceQueryParams = React.useMemo(() => {
    const { range, custom_start, custom_end, ...rest } = evidenceFilters;
    if (range === 'custom') {
      const out = { ...rest };
      if (custom_start) out.from_utc = new Date(custom_start).toISOString();
      if (custom_end) out.to_utc = new Date(custom_end).toISOString();
      return out;
    }
    const mins = { '15m': 15, '30m': 30, '1h': 60, '6h': 360, '24h': 1440, '7d': 10080 }[range];
    if (mins) return { ...rest, from_utc: new Date(Date.now() - mins * 60 * 1000).toISOString() };
    return rest;
  }, [evidenceFilters]);

  // Decoupled read-only polling for Module 06 Evidence Explorer (12s list/summary; no timeline/recovery polling).
  const evidenceData = useEvidenceData({
    enabled: Boolean(user) && page === 'evidence' && autoRefresh && canAccessModule(user?.role, 'evidence'),
    filters: evidenceQueryParams,
    selectedIncidentId: evidenceFilters.incident_id ? Number(evidenceFilters.incident_id) : null,
  });

  // Decoupled read-only hook for Module 07 Active Diagnostics (loads once on enter/selection; never auto-runs probes).
  const diagnosticsData = useDiagnosticsData({
    enabled: Boolean(user) && page === 'diagnostics' && canAccessModule(user?.role, 'diagnostics'),
    selectedIncidentId,
    onAutoSelect: (incId) => setSelectedIncidentId(incId),
  });
  const [invariantsOperationalOnly, setInvariantsOperationalOnly] = useState(true);
  // Decoupled read-only polling hook for Module 08 Behavioral Validation (15s summary/evals/violations; never auto-evaluates).
  const invariantsData = useInvariantsData({
    enabled: Boolean(user) && page === 'invariants' && canAccessModule(user?.role, 'invariants'),
    operationalOnly: invariantsOperationalOnly,
  });

  const [recsOperationalOnly, setRecsOperationalOnly] = useState(true);
  // Decoupled read-only polling hook for Module 09 Recommendations (15s recs/approvals; never auto-generates/simulates).
  const recommendationsData = useRecommendationsData({
    enabled: Boolean(user) && page === 'recommendations' && canAccessModule(user?.role, 'recommendations'),
    selectedIncidentId,
    operationalOnly: recsOperationalOnly,
  });

  const [approvalsOperationalOnly, setApprovalsOperationalOnly] = useState(true);
  // Decoupled read-only polling hook for Module 10 Approval Center (10s approvals/recs; never auto-decides/executes).
  const approvalsData = useApprovalsData({
    enabled: Boolean(user) && page === 'approvals' && canAccessModule(user?.role, 'approvals'),
    operationalOnly: approvalsOperationalOnly,
  });

  const [verificationOperationalOnly, setVerificationOperationalOnly] = useState(true);
  // Decoupled read-only polling hook for Module 11 Recovery Verification (single joined request every 15s).
  const verificationData = useVerificationData({
    enabled: Boolean(user) && page === 'verification' && canAccessModule(user?.role, 'verification'),
    operationalOnly: verificationOperationalOnly,
  });

  const [auditFilters, setAuditFilters] = useState({
    q: '', actor_id: '', entity_type: 'ALL', outcome: 'ALL', actor_kind: 'ALL',
    range: 'ALL', custom_start: '', custom_end: '', sort_dir: 'desc', limit: 25, offset: 0,
  });

  const auditQueryParams = React.useMemo(() => {
    const { range, custom_start, custom_end, ...rest } = auditFilters;
    if (range === 'custom') {
      const out = { ...rest };
      if (custom_start) out.start_utc = new Date(custom_start).toISOString();
      if (custom_end) out.end_utc = new Date(custom_end).toISOString();
      return out;
    }
    const mins = { '1h': 60, '24h': 1440, '7d': 10080, '30d': 43200 }[range];
    if (mins) return { ...rest, start_utc: new Date(Date.now() - mins * 60 * 1000).toISOString() };
    return rest;
  }, [auditFilters]);

  // Decoupled read-only polling hook for Module 12 Audit History (15s list/summary; manual chain verify).
  const auditData = useAuditData({
    enabled: Boolean(user) && page === 'audit' && canAccessModule(user?.role, 'audit'),
    filters: auditQueryParams,
  });

  // Probe existing cookie session once on initial mount.
  useEffect(() => {
    let active = true;
    api.me()
      .then((u) => {
        if (active) {
          setUser(u);
          setPage(defaultLandingPage(u.role));
        }
      })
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
        const [svcs, sum] = await Promise.all([
          api.services().catch(() => ({ items: [] })),
          api.servicesHealthSummary().catch(() => null),
        ]);
        patch.services = Array.isArray(svcs) ? svcs : (svcs?.items || []);
        patch.servicesHealthSummary = sum;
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
        const targetId = selectedIncidentIdRef.current || incList[0]?.incident_id;

        const [rcaLatest, evidence, diagHistory, remediationHistory] = targetId
          ? await Promise.all([
              api.rcaLatest(targetId).catch(() => null),
              api.incidentEvidence(targetId).catch(() => ({ items: [] })),
              api.diagnosticHistory(targetId).catch(() => []),
              api.remediationHistory(targetId).catch(() => null),
            ])
          : [null, { items: [] }, [], null];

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
  }, [user, page, overviewService, overviewWindow]);

  useEffect(() => {
    if (!user) return undefined;
    // System Overview & Incident Monitoring manage their own decoupled tiered polling hooks.
    if (page === 'overview') return undefined;
    if (page === 'incidents' || page === 'anomalies' || page === 'rca' || page === 'evidence' || page === 'diagnostics' || page === 'invariants' || page === 'recommendations' || page === 'approvals' || page === 'verification' || page === 'audit') {
      if (page === 'diagnostics' || page === 'invariants' || page === 'recommendations' || page === 'approvals' || page === 'verification' || page === 'audit') return undefined;
      if (!canAccessModule(user?.role, 'services')) return undefined;
      // Load services list once for filter dropdown
      api.services().then((svcs) => {
        setData((prev) => ({ ...prev, services: Array.isArray(svcs) ? svcs : (svcs?.items || []) }));
      }).catch(() => {});
      return undefined;
    }
    loadAll(page);
    if (!autoRefresh) return undefined;
    // Service Health refreshes grouped metrics every 15s while live health updates every 3s via useLiveHealth.
    const intervalMs = page === 'services' ? 15000 : 30000;
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') loadAll(page);
    }, intervalMs);
    return () => clearInterval(timer);
  }, [user, page, autoRefresh, loadAll]);

  const loadIncidentDetail = async (incId) => {
    setSelectedIncidentId(incId);
    setIncidentTelemetry(null);
    if (incDetailAbortRef.current) incDetailAbortRef.current.abort();
    const ctrl = new AbortController();
    incDetailAbortRef.current = ctrl;
    setIncidentDetailLoading(true);
    try {
      const res = await api.incidentDetails(incId, { signal: ctrl.signal });
      setSelectedIncidentDetail(res);
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message || 'Failed to load incident details.');
    } finally {
      if (incDetailAbortRef.current === ctrl) setIncidentDetailLoading(false);
    }
  };

  const loadAnomalyDetail = async (anomId) => {
    if (anomDetailAbortRef.current) anomDetailAbortRef.current.abort();
    const ctrl = new AbortController();
    anomDetailAbortRef.current = ctrl;
    setAnomalyDetailLoading(true);
    try {
      const res = await api.anomalyDetails(anomId, { signal: ctrl.signal });
      setSelectedAnomalyDetail(res);
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message || 'Failed to load anomaly details.');
    } finally {
      if (anomDetailAbortRef.current === ctrl) setAnomalyDetailLoading(false);
    }
  };

  const loadIncidentTelemetry = async (incId) => {
    if (incTelAbortRef.current) incTelAbortRef.current.abort();
    const ctrl = new AbortController();
    incTelAbortRef.current = ctrl;
    setIncidentTelemetryLoading(true);
    try {
      const res = await api.incidentTelemetry(incId, { signal: ctrl.signal });
      setIncidentTelemetry(res);
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message || 'Failed to load incident telemetry.');
    } finally {
      if (incTelAbortRef.current === ctrl) setIncidentTelemetryLoading(false);
    }
  };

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

  const navigateTo = useCallback((targetPage) => {
    if (user && !canAccessModule(user.role, targetPage)) {
      setError(`Access denied: role ${user.role} is not permitted to access '${targetPage}'.`);
      return;
    }
    setError('');
    setPage(targetPage);
  }, [user]);

  const handleLogin = async (identifier, password) => {
    clearSessionState();
    const profile = await api.login(identifier, password);
    setError('');
    setNotice('');
    setPage(defaultLandingPage(profile.role));
    setUser(profile);
  };

  const handleLogout = async () => {
    await api.logout();
    clearSessionState();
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

  const visibleNav = NAV
    .map((g) => ({ ...g, items: g.items.filter((i) => canAccessModule(user.role, i.id)) }))
    .filter((g) => g.items.length > 0);
  const currentLabel = visibleNav.flatMap((g) => g.items).find((i) => i.id === page)?.label || 'AURA-Ops';
  const pageAllowed = canAccessModule(user.role, page);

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
                  onClick={() => navigateTo(item.id)}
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
            <NotificationBell
              user={user}
              onNavigateIncident={(incId) => {
                setSelectedIncidentId(incId);
                setPage('incidents');
                loadIncidentDetail(incId);
              }}
              onOpenApprovals={() => setPage('approvals')}
            />
            <span className="mono dim">{user.username}</span>
            <Badge value={user.role} />
            <button className="btn btn-sm" onClick={loadAll}><RefreshCw size={12} /> Refresh</button>
            <button className="btn btn-danger btn-sm" onClick={handleLogout}><LogOut size={12} /> Logout</button>
          </div>
        </header>

        <main className="content">
          {error && <div className="banner-err">{error}</div>}
          {notice && <div className="banner-info">{notice}</div>}
          <LiveHealthToasts
            notifications={liveHealth.notifications}
            onDismiss={liveHealth.dismissNotification}
            onOpenIncident={(incId) => {
              setSelectedIncidentId(incId);
              setPage('incidents');
              loadIncidentDetail(incId);
            }}
          />

          {!pageAllowed && (
            <div className="card" role="alert">
              <div className="card-title"><span>Access Denied</span></div>
              <p className="dim">
                Your role (<strong className="mono">{user.role}</strong>) is not authorized to access this module.
              </p>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => setPage(defaultLandingPage(user.role))}>
                Return to Home
              </button>
            </div>
          )}

          {pageAllowed && page === 'overview' && (
            <OverviewPage
              data={data}
              liveHealth={liveHealth.snapshot}
              liveConnection={liveHealth.connectionState}
              overviewSummary={overviewData.summary}
              overviewActivity={overviewData.activity}
              overviewMetrics={overviewData.metrics}
              metricsLoading={overviewData.metricsLoading}
              backendUnavailable={overviewData.backendUnavailable || liveHealth.connectionState === 'disconnected'}
              user={user}
              overviewService={overviewService}
              overviewWindow={overviewWindow}
              autoRefresh={autoRefresh}
              lastUpdated={liveHealth.lastUpdated || overviewData.lastUpdated || lastUpdated}
              onServiceChange={setOverviewService}
              onWindowChange={setOverviewWindow}
              onToggleAutoRefresh={() => setAutoRefresh((v) => !v)}
              onRefresh={() => {
                liveHealth.refreshNow();
                overviewData.refreshAll();
              }}
              onSelectIncident={(incId) => {
                setPage('incidents');
                loadIncidentDetail(incId);
              }}
              onSelectService={(svcId) => {
                setPage('services');
                loadServiceDetail(svcId, svcWindow);
              }}
              onNavigate={setPage}
              onLogout={handleLogout}
            />
          )}
          {page === 'services' && (
            <ServiceHealthPage
              services={data.services}
              healthSummary={data.servicesHealthSummary}
              liveHealth={liveHealth.snapshot}
              liveConnection={liveHealth.connectionState}
              graph={data.graph}
              selectedDetail={selectedServiceDetail}
              detailLoading={serviceDetailLoading}
              windowMinutes={svcWindow}
              autoRefresh={autoRefresh}
              lastUpdated={liveHealth.lastUpdated || lastUpdated}
              onWindowChange={(w) => {
                setSvcWindow(w);
                if (selectedServiceDetail?.service?.service_id) loadServiceDetail(selectedServiceDetail.service.service_id, w);
              }}
              onToggleAutoRefresh={() => setAutoRefresh((v) => !v)}
              onRefresh={() => {
                liveHealth.refreshNow();
                loadAll('services');
              }}
              onSelectService={(id) => loadServiceDetail(id, svcWindow)}
              onSelectIncident={(incId) => {
                setSelectedIncidentId(incId);
                setPage('incidents');
                loadIncidentDetail(incId);
              }}
              onCloseDetail={() => setSelectedServiceDetail(null)}
              onNavigate={setPage}
            />
          )}
          {page === 'incidents' && (
            <IncidentMonitoringPage
              items={incidentsData.items}
              total={incidentsData.total}
              summary={incidentsData.summary}
              services={data.services}
              filters={incidentFilters}
              onFiltersChange={setIncidentFilters}
              selectedDetail={selectedIncidentDetail}
              detailLoading={incidentDetailLoading}
              incidentTelemetry={incidentTelemetry}
              telemetryLoading={incidentTelemetryLoading}
              onLoadTelemetry={(id) => loadIncidentTelemetry(id)}
              selectedIncidentId={selectedIncidentId}
              userRole={user?.role || 'VIEWER'}
              autoRefresh={autoRefresh}
              backendUnavailable={incidentsData.backendUnavailable}
              lastUpdated={incidentsData.lastUpdated}
              onToggleAutoRefresh={() => setAutoRefresh((v) => !v)}
              onRefresh={incidentsData.refreshAll}
              onExportCsv={async () => {
                try {
                  const csv = await api.incidentsExportCsv(incidentQueryParams);
                  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement('a');
                  a.href = url;
                  a.download = 'aura-ops-incidents.csv';
                  a.click();
                  URL.revokeObjectURL(url);
                } catch (e) { setError(e.message || 'CSV export failed.'); }
              }}
              onSelectIncident={(id) => loadIncidentDetail(id)}
              onCloseDetail={() => setSelectedIncidentDetail(null)}
              onTransitionStatus={async (id, targetStatus, rationale, currentStatus) => {
                await act(async () => {
                  // Run OPEN -> INVESTIGATING -> RESOLVED atomically inside one try/catch so step 1 errors stop step 2.
                  if (targetStatus === 'RESOLVED' && currentStatus === 'OPEN') {
                    await api.updateIncidentStatus(id, 'INVESTIGATING', 'Operator started resolution workflow via Incident Monitoring');
                  }
                  await api.updateIncidentStatus(id, targetStatus, rationale);
                  await loadIncidentDetail(id);
                  incidentsData.refreshAll();
                }, `Incident #${id} transitioned to ${targetStatus}.`, `inc:${id}:${targetStatus}`);
              }}
              onNavigateModule={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                setPage(targetPage);
              }}
              onOpenService={(svcId) => {
                setPage('services');
                loadServiceDetail(svcId, svcWindow);
              }}
            />
          )}
          {page === 'anomalies' && (
            <AnomalyTimelinePage
              items={anomaliesData.items}
              total={anomaliesData.total}
              analytics={anomaliesData.analytics}
              timeline={anomaliesData.timeline}
              services={data.services}
              filters={anomalyFilters}
              onFiltersChange={setAnomalyFilters}
              timelineService={tlService}
              timelineMetric={tlMetric}
              timelineWindow={tlWindow}
              onTimelineChange={(svc, met, win) => { setTlService(svc); setTlMetric(met); setTlWindow(win); }}
              selectedDetail={selectedAnomalyDetail}
              detailLoading={anomalyDetailLoading}
              autoRefresh={autoRefresh}
              backendUnavailable={anomaliesData.backendUnavailable}
              lastUpdated={anomaliesData.lastUpdated}
              userRole={user?.role || 'VIEWER'}
              busyActionKey={busyActionKey}
              onToggleAutoRefresh={() => setAutoRefresh((v) => !v)}
              onRefresh={anomaliesData.refreshAll}
              onRunDetection={() => act(async () => {
                await api.runDetection({ window_minutes: tlWindow || 30, step_sec: 15 });
                anomaliesData.refreshAll();
              }, 'Anomaly detection sweep completed.', 'det:run')}
              onTrainModels={() => act(async () => {
                await api.trainModels({ window_minutes: 60, step_sec: 15 });
                anomaliesData.refreshAll();
              }, 'Isolation Forest models trained on historical telemetry.', 'det:train')}
              onSelectAnomaly={(id) => loadAnomalyDetail(id)}
              onCloseDetail={() => setSelectedAnomalyDetail(null)}
              onOpenIncident={(incId) => { setPage('incidents'); loadIncidentDetail(incId); }}
              onOpenRca={(incId) => { setSelectedIncidentId(incId); setPage('rca'); }}
              onOpenEvidence={(incId) => {
                setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                setSelectedIncidentId(incId);
                setPage('evidence');
              }}
            />
          )}
          {page === 'rca' && (
            <RcaDashboardPage
              incidents={rcaData.incidents}
              incidentsTotal={rcaData.incidentsTotal}
              filters={rcaFilters}
              onFiltersChange={setRcaFilters}
              selectedIncidentId={selectedIncidentId}
              onSelectIncident={(incId) => { setSelectedIncidentId(incId); setRcaVersionOverride(null); }}
              context={rcaVersionOverride && rcaData.context
                ? { ...rcaData.context, analysis: rcaVersionOverride.analysis, candidates: rcaVersionOverride.candidates }
                : rcaData.context}
              contextLoading={rcaData.contextLoading}
              liveHealth={liveHealth.snapshot}
              userRole={user?.role || 'VIEWER'}
              backendUnavailable={rcaData.backendUnavailable}
              lastUpdated={rcaData.lastUpdated}
              busyAction={busyActionKey === 'rca:analyze' ? 'analyze' : null}
              onRefresh={() => { setRcaVersionOverride(null); rcaData.refreshAll(); }}
              onRunAnalysis={(incId) => act(async () => {
                setRcaVersionOverride(null);
                await api.rcaAnalyze(incId, {});
                rcaData.refreshAll();
              }, `RCA executed for incident #${incId}.`, 'rca:analyze')}
              onSelectVersion={async (analysisId) => {
                try {
                  const res = await api.rcaAnalysis(analysisId);
                  setRcaVersionOverride(res);
                  setNotice(`Viewing saved analysis ${res.analysis?.analysis_id} (iter #${res.analysis?.iteration_no}).`);
                } catch (e) { setError(e.message || 'Failed to load analysis version.'); }
              }}
              onOpenEvidence={(incId) => {
                setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                setSelectedIncidentId(incId);
                setPage('evidence');
              }}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                setPage(targetPage);
                if (targetPage === 'incidents' && incId) loadIncidentDetail(incId);
              }}
              onOpenServiceByName={(svcName) => {
                const match = data.services.find((s) => s.name === svcName);
                if (match) {
                  setPage('services');
                  loadServiceDetail(match.service_id, svcWindow);
                }
              }}
            />
          )}
          {page === 'evidence' && (
            <EvidenceExplorerPage
              items={evidenceData.items}
              total={evidenceData.total}
              summary={evidenceData.summary}
              incidents={evidenceData.incidents}
              incidentContext={evidenceData.incidentContext}
              services={data.services}
              filters={evidenceFilters}
              onFiltersChange={setEvidenceFilters}
              selectedDetail={selectedEvidenceDetail}
              detailLoading={evidenceDetailLoading}
              traceCorrelation={traceCorrelation}
              traceLoading={traceLoading}
              backendUnavailable={evidenceData.backendUnavailable}
              lastUpdated={evidenceData.lastUpdated}
              onRefresh={evidenceData.refreshAll}
              onSelectEvidence={async (evId) => {
                if (evDetailAbortRef.current) evDetailAbortRef.current.abort();
                const ctrl = new AbortController();
                evDetailAbortRef.current = ctrl;
                setEvidenceDetailLoading(true);
                try {
                  const res = await api.evidenceDetails(evId, { signal: ctrl.signal });
                  setSelectedEvidenceDetail(res);
                } catch (e) {
                  if (e.name !== 'AbortError') setError(e.message || 'Failed to load evidence details.');
                } finally {
                  if (evDetailAbortRef.current === ctrl) setEvidenceDetailLoading(false);
                }
              }}
              onCloseDetail={() => setSelectedEvidenceDetail(null)}
              onCorrelateTrace={async (traceId) => {
                if (traceAbortRef.current) traceAbortRef.current.abort();
                const ctrl = new AbortController();
                traceAbortRef.current = ctrl;
                setTraceLoading(true);
                try {
                  const res = await api.evidenceCorrelateTrace(traceId, { signal: ctrl.signal });
                  setTraceCorrelation(res);
                } catch (e) {
                  if (e.name !== 'AbortError') setError(e.message || 'Failed to correlate trace.');
                } finally {
                  if (traceAbortRef.current === ctrl) setTraceLoading(false);
                }
              }}
              onCloseTrace={() => setTraceCorrelation(null)}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                setPage(targetPage);
                if (targetPage === 'incidents' && incId) loadIncidentDetail(incId);
              }}
            />
          )}
          {page === 'diagnostics' && (
            <ActiveDiagnosticsPage
              incidents={diagnosticsData.incidents}
              selectedIncidentId={selectedIncidentId}
              onSelectIncident={(incId) => setSelectedIncidentId(incId)}
              probes={diagnosticsData.probes}
              uncertainty={diagnosticsData.uncertainty}
              utilities={diagnosticsData.utilities}
              history={diagnosticsData.history}
              sessionDetail={diagnosticsData.sessionDetail}
              missingRca={diagnosticsData.missingRca}
              loading={diagnosticsData.loading}
              userRole={user?.role || 'VIEWER'}
              backendUnavailable={diagnosticsData.backendUnavailable}
              lastUpdated={diagnosticsData.lastUpdated}
              busyRun={busyActionKey === 'diag:run'}
              onRefresh={diagnosticsData.refreshAll}
              onRunDiagnostics={(incId) => act(async () => {
                await api.diagnosticRun(incId, { strategy: 'IG_OVER_COST', max_probes: 3, max_cost_budget: 6.0 });
                diagnosticsData.refreshAll();
              }, `Diagnostic session completed for incident #${incId}.`, 'diag:run')}
              onSelectSession={(sid) => diagnosticsData.loadSession(sid)}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                if (targetPage === 'evidence' && incId) {
                  setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                }
                setPage(targetPage);
              }}
            />
          )}
          {page === 'invariants' && (
            <BehavioralValidationPage
              invariants={invariantsData.invariants}
              evaluations={invariantsData.evaluations}
              violations={invariantsData.violations}
              summary={invariantsData.summary}
              schedulerStatus={invariantsData.schedulerStatus}
              operationalOnly={invariantsOperationalOnly}
              onToggleOperationalOnly={() => setInvariantsOperationalOnly((v) => !v)}
              userRole={user?.role || 'VIEWER'}
              busyActionKey={busyActionKey}
              backendUnavailable={invariantsData.backendUnavailable}
              lastUpdated={invariantsData.lastUpdated}
              onRefresh={invariantsData.refreshAll}
              onEvaluateAll={() => act(async () => {
                await api.evaluateAllInvariants();
                invariantsData.refreshAll();
              }, 'Evaluated all 11 invariants (read-only).', 'inv:all')}
              onEvaluateOne={(code) => act(async () => {
                await api.evaluateInvariant(code);
                invariantsData.refreshAll();
              }, `Evaluated ${code} (read-only).`, `inv:${code}`)}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                if (targetPage === 'evidence' && incId) {
                  setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                }
                setPage(targetPage);
                if (targetPage === 'incidents' && incId) loadIncidentDetail(incId);
              }}
            />
          )}
          {page === 'recommendations' && (
            <RecommendationsSimplifiedPage
              recommendations={recommendationsData.recommendations}
              approvals={recommendationsData.approvals}
              actions={recommendationsData.actions}
              incidents={recommendationsData.incidents}
              selectedIncidentId={selectedIncidentId}
              onSelectIncident={(incId) => setSelectedIncidentId(incId)}
              incidentContext={recommendationsData.incidentContext}
              operationalOnly={recsOperationalOnly}
              onToggleOperationalOnly={() => setRecsOperationalOnly((v) => !v)}
              userRole={user?.role || 'VIEWER'}
              busyGenerate={busyActionKey === 'rec:generate'}
              busyActionKey={busyActionKey}
              backendUnavailable={recommendationsData.backendUnavailable}
              lastUpdated={recommendationsData.lastUpdated}
              onRefresh={recommendationsData.refreshAll}
              onGenerateRecommendation={(incId) => act(async () => {
                await api.recommendForIncident(incId, {});
                recommendationsData.refreshAll();
              }, `Generated SIMULATION_ONLY recommendation for incident #${incId}.`, 'rec:generate')}
              onSimulate={(recId) => act(async () => {
                await api.simulate(recId, 'SIMULATED_SUCCESS');
                recommendationsData.refreshAll();
              }, `Executed SIMULATION_ONLY recovery and recorded verification for recommendation #${recId}.`, `sim:${recId}`)}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                if (targetPage === 'evidence' && incId) {
                  setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                }
                setPage(targetPage);
              }}
            />
          )}
          {page === 'approvals' && (
            <ApprovalCenterPage
              approvals={approvalsData.approvals}
              recommendations={approvalsData.recommendations}
              operationalOnly={approvalsOperationalOnly}
              onToggleOperationalOnly={() => setApprovalsOperationalOnly((v) => !v)}
              userRole={user?.role || 'VIEWER'}
              currentUsername={user?.username || ''}
              busyApprovalId={busyActionKey?.startsWith('apr:') ? Number(busyActionKey.split(':')[1]) : null}
              backendUnavailable={approvalsData.backendUnavailable}
              lastUpdated={approvalsData.lastUpdated}
              onRefresh={approvalsData.refreshAll}
              onApprove={(id, rationale) => act(async () => {
                await api.approve(id, rationale);
                approvalsData.refreshAll();
              }, `Approval #${id} approved (no automatic execution).`, `apr:${id}`)}
              onReject={(id, rationale) => act(async () => {
                await api.reject(id, rationale);
                approvalsData.refreshAll();
              }, `Approval #${id} rejected.`, `apr:${id}`)}
              onRequestInvestigation={(id, rationale) => act(async () => {
                await api.requestInvestigation(id, rationale);
                approvalsData.refreshAll();
              }, `Approval #${id} returned for further investigation.`, `apr:${id}`)}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                if (targetPage === 'evidence' && incId) {
                  setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                }
                setPage(targetPage);
                if (targetPage === 'incidents' && incId) loadIncidentDetail(incId);
              }}
            />
          )}
          {page === 'verification' && (
            <RecoveryVerificationPage
              records={verificationData.records}
              operationalOnly={verificationOperationalOnly}
              onToggleOperationalOnly={() => setVerificationOperationalOnly((v) => !v)}
              backendUnavailable={verificationData.backendUnavailable}
              lastUpdated={verificationData.lastUpdated}
              onRefresh={verificationData.refreshAll}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                if (targetPage === 'evidence' && incId) {
                  setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                }
                setPage(targetPage);
                if (targetPage === 'incidents' && incId) loadIncidentDetail(incId);
              }}
            />
          )}
          {page === 'audit' && (
            <AuditHistoryPage
              items={auditData.items}
              total={auditData.total}
              summary={auditData.summary}
              chainState={auditData.chainState}
              filters={auditFilters}
              onFiltersChange={setAuditFilters}
              userRole={user?.role || 'VIEWER'}
              backendUnavailable={auditData.backendUnavailable}
              lastUpdated={auditData.lastUpdated}
              onRefresh={auditData.refreshAll}
              onVerifyIntegrity={auditData.verifyIntegrity}
              onExportCsv={async () => {
                try {
                  const csv = await api.auditExportCsv(auditQueryParams);
                  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement('a');
                  a.href = url;
                  a.download = 'aura-ops-audit-history.csv';
                  a.click();
                  URL.revokeObjectURL(url);
                } catch (e) { setError(e.message || 'Audit CSV export failed.'); }
              }}
              onNavigate={(targetPage, incId) => {
                if (incId) setSelectedIncidentId(incId);
                if (targetPage === 'evidence' && incId) {
                  setEvidenceFilters((f) => ({ ...f, incident_id: String(incId), offset: 0 }));
                }
                setPage(targetPage);
                if (targetPage === 'incidents' && incId) loadIncidentDetail(incId);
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
