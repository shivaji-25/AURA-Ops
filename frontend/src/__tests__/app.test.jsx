import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LoginPage } from '../pages/LoginPage';
import { OverviewPage } from '../pages/MonitoringPages';
import { InvariantsPage } from '../pages/DiagnosisPages';
import { ServiceHealthPage } from '../pages/ServiceHealthPage';
import { IncidentMonitoringPage } from '../pages/IncidentMonitoringPage';
import { AnomalyTimelinePage } from '../pages/AnomalyTimelinePage';
import { RcaDashboardPage } from '../pages/RcaDashboardPage';
import { EvidenceExplorerPage } from '../pages/EvidenceExplorerPage';
import { ActiveDiagnosticsPage } from '../pages/ActiveDiagnosticsPage';
import { BehavioralValidationPage } from '../pages/BehavioralValidationPage';
import { RecommendationsSimplifiedPage } from '../pages/RecommendationsSimplifiedPage';
import { ApprovalCenterPage } from '../pages/ApprovalCenterPage';
import { RecoveryVerificationPage } from '../pages/RecoveryVerificationPage';
import { AuditHistoryPage } from '../pages/AuditHistoryPage';
import { Badge } from '../components/Badge';
import { LiveHealthToasts } from '../components/LiveHealthToasts';
import { useLiveHealth } from '../hooks/useLiveHealth';

if (typeof globalThis.ResizeObserver === 'undefined') {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

describe('AURA-Ops Frontend Components', () => {
  it('renders Badge with semantic label', () => {
    render(<Badge value="PASSED" />);
    expect(screen.getByText('PASSED')).toBeInTheDocument();
  });

  it('renders LoginPage with branding, SIMULATION_ONLY pill, and show/hide password toggle', () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByText('AURA-Ops')).toBeInTheDocument();
    expect(screen.getByText('SIMULATION_ONLY')).toBeInTheDocument();

    const pwInput = screen.getByPlaceholderText('Enter password');
    expect(pwInput).toHaveAttribute('type', 'password');
    fireEvent.click(screen.getByLabelText('Show password'));
    expect(pwInput).toHaveAttribute('type', 'text');
  });

  it('validates empty form and displays authentication errors', async () => {
    const mockLogin = vi.fn().mockRejectedValue(new Error('Invalid username/email or password.'));
    render(<LoginPage onLogin={mockLogin} />);

    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/enter your username/i);

    fireEvent.change(screen.getByPlaceholderText(/admin or admin@example/i), { target: { value: 'admin' } });
    fireEvent.change(screen.getByPlaceholderText('Enter password'), { target: { value: 'wrongpass' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith('admin', 'wrongpass');
      expect(screen.getByRole('alert')).toHaveTextContent(/invalid username/i);
    });
  });

  it('never displays UNKNOWN services as healthy on simplified 6-section OverviewPage', () => {
    const services = [
      { service_id: 1, name: 'api-gateway', health_status: 'UP', port: 8080 },
      { service_id: 8, name: 'frontend', health_status: 'UNKNOWN', port: 80 },
      { service_id: 9, name: 'mysql-db', health_status: 'UNKNOWN', port: 3307 },
    ];
    render(
      <OverviewPage
        data={{
          services,
          incidents: [{ incident_id: 1, title: 'Gateway timeout', severity: 'HIGH', status: 'OPEN' }],
          incidentsTotal: 58,
          anomalies: [],
          anomaliesTotal: 48,
          telemetryOverview: null,
          healthStatus: { status: 'ok', dependencies: { mysql: 'ok', prometheus: 'ok', loki: 'ok', tempo: 'ok' } },
        }}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByTestId('overview-kpi-grid').children).toHaveLength(6);
    expect(screen.getByText('1 / 3')).toBeInTheDocument();
    expect(screen.getByText('48')).toBeInTheDocument();
    expect(screen.getAllByText(/Telemetry unavailable or insufficient data/i).length).toBe(4);
    expect(screen.getAllByText('UNKNOWN').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Monitoring Infrastructure Status')).toBeInTheDocument();
    expect(screen.queryByText(/Pending Approvals/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Behavioral Coverage/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Recent Application Errors/i)).not.toBeInTheDocument();
  });

  it('renders 6 KPI cards, 5 active incidents, infra status, nav buttons, and disconnected alert on OverviewPage', () => {
    const onNav = vi.fn();
    const onSelInc = vi.fn();
    render(
      <OverviewPage
        data={{ services: [] }}
        overviewSummary={{
          overall_health: 'CRITICAL',
          services: { total: 9, healthy: 6, down: 3, degraded: 0, recovering: 0, unknown: 0 },
          incidents: { total: 63, active: 12, active_critical: 4, active_operational: 10, active_critical_operational: 3 },
          anomalies: { total: 52, active: 8, in_window: 5, window_minutes: 15 },
          dependencies: {
            backend: { status: 'UP' },
            mysql: { status: 'UP' },
            prometheus: { status: 'UP' },
            grafana: { status: 'UP' },
            loki: { status: 'UP' },
            tempo: { status: 'UP' },
          },
        }}
        overviewActivity={{
          active_incidents: [
            { incident_id: 99, title: 'Payment timeout', service_name: 'payment-service', severity: 'CRITICAL', status: 'OPEN', started_at: '2026-12-26T10:00:00Z' },
          ],
          totals: { open_incidents: 12 },
        }}
        overviewMetrics={{
          service_matrix: { 'api-gateway': { p95_ms: 42.5, error_ratio_pct: 0.4 } },
          series: {},
        }}
        backendUnavailable={true}
        onRefresh={vi.fn()}
        onNavigate={onNav}
        onSelectIncident={onSelInc}
      />,
    );
    expect(screen.getByRole('alert')).toHaveTextContent(/Backend disconnected/i);
    expect(screen.getByTestId('overview-kpi-grid').children).toHaveLength(6);
    expect(screen.getByText('Service Health')).toBeInTheDocument();
    expect(screen.getByText('Active Incidents')).toBeInTheDocument();
    expect(screen.getByText('Critical Alerts')).toBeInTheDocument();
    expect(screen.getByText('Recent Anomalies')).toBeInTheDocument();
    expect(screen.getByText('42.5 ms')).toBeInTheDocument();
    expect(screen.getByText('0.4%')).toBeInTheDocument();
    expect(screen.getByText('#99')).toBeInTheDocument();
    expect(screen.getByText('Payment timeout')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View All Services/i }));
    expect(onNav).toHaveBeenCalledWith('services');
    fireEvent.click(screen.getByRole('button', { name: /View All Incidents/i }));
    expect(onNav).toHaveBeenCalledWith('incidents');
    fireEvent.click(screen.getByRole('button', { name: /View \/ Resolve/i }));
    expect(onSelInc).toHaveBeenCalledWith(99);
  });

  it('disables InvariantsPage evaluation buttons while in-flight to prevent duplicate POSTs', () => {
    const invariants = [
      { invariant_code: 'INV-10', name: 'Settlement Overpayment Check', primary_service: 'admin-service', severity: 'HIGH', availability: 'REQUIRES_RO_DB_APPROVAL' },
    ];
    const onEvalAll = vi.fn();
    const onEvalOne = vi.fn();

    const { rerender } = render(
      <InvariantsPage
        invariants={invariants}
        evaluations={[]}
        summary={{ total_registered: 11, passed: 1, failed: 0, insufficient_evidence: 10, not_evaluated: 0, conclusive_coverage_pct: 9.09, ro_evidence_enabled: true, total_evaluations: 11 }}
        userRole="OPERATOR"
        busyActionKey="inv:INV-10"
        onEvaluateAll={onEvalAll}
        onEvaluateOne={onEvalOne}
      />,
    );

    const evalAllBtn = screen.getByRole('button', { name: /evaluate all/i });
    const runBtn = screen.getByRole('button', { name: /running/i });
    expect(evalAllBtn).toBeDisabled();
    expect(runBtn).toBeDisabled();

    rerender(
      <InvariantsPage
        invariants={invariants}
        evaluations={[]}
        summary={{ total_registered: 11, passed: 1, failed: 0, insufficient_evidence: 10, not_evaluated: 0, conclusive_coverage_pct: 9.09, ro_evidence_enabled: true, total_evaluations: 11 }}
        userRole="OPERATOR"
        busyActionKey={null}
        onEvaluateAll={onEvalAll}
        onEvaluateOne={onEvalOne}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /^run$/i }));
    expect(onEvalOne).toHaveBeenCalledTimes(1);
    expect(onEvalOne).toHaveBeenCalledWith('INV-10');
  });

  it('renders simplified 5-section ServiceHealthPage with clickable KPIs, stale filter, drawer, and recent changes', () => {
    const items = [
      { service_id: 1, name: 'api-gateway', service_type: 'GATEWAY', port: 8080, criticality_tier: 'CRITICAL', health_status: 'UP', telemetry_freshness: 'FRESH', cpu_pct: 2.1, heap_mb: 53.3, p95_ms: 8.2 },
      { service_id: 6, name: 'notification-service', service_type: 'MICROSERVICE', port: 8085, is_internal_only: true, criticality_tier: 'MEDIUM', health_status: 'DOWN', telemetry_freshness: 'STALE', cpu_pct: null, heap_mb: null, p95_ms: null, last_failure_at: '2026-12-26T10:00:00Z' },
      { service_id: 8, name: 'frontend', service_type: 'FRONTEND', port: 80, criticality_tier: 'HIGH', health_status: 'UNKNOWN', telemetry_freshness: 'MISSING', cpu_pct: null, heap_mb: null, p95_ms: null },
    ];
    const onSelect = vi.fn();
    const onNav = vi.fn();
    const onSelInc = vi.fn();
    render(
      <ServiceHealthPage
        services={items}
        liveHealth={{
          counts: { total: 3, healthy: 1, degraded: 0, down: 1, recovering: 0, unknown: 1 },
          items: items.map((x) => ({ ...x, service_name: x.name })),
          recent_transitions: [
            { service_name: 'notification-service', previous_status: 'UP', new_status: 'DOWN', reason: 'Scrape failed', timestamp: '2026-12-26T10:00:00Z' },
          ],
        }}
        liveConnection="live"
        selectedDetail={{
          service: items[1],
          incidents: [{ incident_id: 63, severity: 'HIGH', status: 'OPEN' }],
          downstream_services: ['mysql-db'],
          series: { cpu_pct: [], jvm_heap_mb: [], http_latency_p95_ms: [], http_error_ratio_pct: [] },
        }}
        onRefresh={vi.fn()}
        onSelectService={onSelect}
        onSelectIncident={onSelInc}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByTestId('service-health-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText('LIVE')).toBeInTheDocument();
    expect(screen.getByText('internal')).toBeInTheDocument();
    expect(screen.getByText('Scrape failed')).toBeInTheDocument();
    expect(screen.queryByText(/Interactive Service Dependency Graph/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^LOGS$/i })).not.toBeInTheDocument();

    // Click Down Services card filters table
    fireEvent.click(screen.getByRole('button', { name: /Down Services/i }));
    expect(screen.getByText(/Services \(1 \/ 3\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Total Services/i }));
    expect(screen.getByText(/Services \(3 \/ 3\)/i)).toBeInTheDocument();

    // Stale filter
    fireEvent.click(screen.getByLabelText(/Stale only/i));
    expect(screen.getByText(/Services \(1 \/ 3\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/Stale only/i));

    // Drawer actions
    fireEvent.click(screen.getByRole('button', { name: /Resolve Incident #63/i }));
    expect(onSelInc).toHaveBeenCalledWith(63);
    fireEvent.click(screen.getByRole('button', { name: /View Evidence/i }));
    expect(onNav).toHaveBeenCalledWith('evidence');
    expect(screen.getByText(/CPU Utilization \(Process\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Memory Usage \(JVM Heap\)/i)).toBeInTheDocument();
    expect(screen.getByText(/HTTP Response Time \(P95\)/i)).toBeInTheDocument();
    expect(screen.getByText(/HTTP Error Rate/i)).toBeInTheDocument();
  });

  it('renders live failure & recovery notifications and ServiceHealthPage live pill', () => {
    const items = [
      { service_id: 1, name: 'api-gateway', service_type: 'GATEWAY', port: 8080, criticality_tier: 'CRITICAL', health_status: 'DOWN' },
      { service_id: 8, name: 'frontend', service_type: 'FRONTEND', port: 80, criticality_tier: 'HIGH', health_status: 'UP' },
    ];
    const onOpenInc = vi.fn();
    render(
      <>
        <LiveHealthToasts
          notifications={[
            {
              id: '1:api-gateway:DOWN',
              tone: 'down',
              title: 'API Gateway is unavailable. Service health checks failed.',
              display_name: 'API Gateway',
              observed_at: '2026-12-26T10:00:00Z',
              health_source: 'prometheus_target',
              health_reason: 'Connection refused',
              incident_id: 42,
              incident_key: 'INC-TEST42',
            },
          ]}
          onDismiss={vi.fn()}
          onOpenIncident={onOpenInc}
        />
        <ServiceHealthPage
          services={items}
          liveHealth={{
            counts: { total: 2, healthy: 1, degraded: 0, down: 1, recovering: 0, unknown: 0 },
            items: items.map((x) => ({ ...x, service_name: x.name })),
            recent_transitions: [],
          }}
          liveConnection="disconnected"
          onRefresh={vi.fn()}
          onSelectService={vi.fn()}
        />
      </>,
    );
    expect(screen.getByText(/API Gateway is unavailable/i)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(/Backend disconnected/i);
    fireEvent.click(screen.getByRole('button', { name: /INC-TEST42/i }));
    expect(onOpenInc).toHaveBeenCalledWith(42);
  });

  it('useLiveHealth deduplicates notifications and halts polling immediately on 401', async () => {
    const mockPoll = vi.fn()
      // 1st poll seeds transition #1 (no fake popup on initial load)
      .mockResolvedValueOnce({
        prometheus_available: true,
        snapshot_at: '2026-12-26T10:00:00Z',
        recent_transitions: [{ event_id: 1, service_name: 'payment-service', display_name: 'Payment Service', previous_status: 'UP', new_status: 'DOWN', observed_at: '2026-12-26T09:59:50Z' }],
      })
      // 2nd poll adds transition #2 -> notification appears once
      .mockResolvedValueOnce({
        prometheus_available: true,
        snapshot_at: '2026-12-26T10:00:03Z',
        recent_transitions: [
          { event_id: 2, service_name: 'api-gateway', display_name: 'API Gateway', previous_status: 'UP', new_status: 'DOWN', observed_at: '2026-12-26T10:00:03Z' },
          { event_id: 1, service_name: 'payment-service', display_name: 'Payment Service', previous_status: 'UP', new_status: 'DOWN', observed_at: '2026-12-26T09:59:50Z' },
        ],
      })
      // 3rd poll returns 401 -> stops polling cleanly
      .mockRejectedValueOnce(Object.assign(new Error('Unauthorized'), { status: 401 }));

    function Harness() {
      const h = useLiveHealth({ enabled: true, intervalMs: 25, pollFn: mockPoll });
      return (
        <div>
          <span data-testid="conn">{h.connectionState}</span>
          <span data-testid="count">{h.notifications.length}</span>
          {h.notifications.map((n) => <div key={n.id}>{n.title}</div>)}
        </div>
      );
    }

    render(<Harness />);
    await waitFor(() => expect(screen.getByTestId('conn')).toHaveTextContent('auth_expired'), { timeout: 2000 });
    expect(screen.getByTestId('count')).toHaveTextContent('1');
    expect(screen.getByText(/API Gateway is unavailable/i)).toBeInTheDocument();
    expect(mockPoll).toHaveBeenCalledTimes(3);
  });

  it('renders simplified 5-section IncidentMonitoringPage KPIs, 2 charts, filters, drawer, and RBAC', () => {
    const onNavMod = vi.fn();
    const { rerender } = render(
      <IncidentMonitoringPage
        items={[]}
        total={0}
        summary={{ total: 0, open: 0, critical: 0, investigating: 0, resolved: 0 }}
        services={[{ service_id: 1, name: 'api-gateway' }]}
        filters={{ status: 'ALL', severity: 'ALL', source: 'ALL', range: 'ALL', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        backendUnavailable={true}
        userRole="VIEWER"
        onRefresh={vi.fn()}
      />,
    );
    expect(screen.getByRole('alert')).toHaveTextContent(/Backend connection lost/i);
    expect(screen.getByTestId('incident-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText(/No incidents match/i)).toBeInTheDocument();

    rerender(
      <IncidentMonitoringPage
        items={[{ incident_id: 62, incident_key: 'INC-62', title: 'Booking unavailable', service_name: 'booking-service', severity: 'CRITICAL', status: 'OPEN', source: 'AUTO_DETECTED', started_at: '2026-12-26T10:21:52Z', duration_seconds: 120 }]}
        total={1}
        summary={{ total: 1, open: 1, critical: 1, investigating: 0, resolved: 0, by_severity: { CRITICAL: 1 }, trend: [{ bucket: '2026-12-26 10:00', total: 1 }] }}
        services={[{ service_id: 4, name: 'booking-service' }]}
        filters={{ status: 'ALL', severity: 'ALL', source: 'ALL', range: 'ALL', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        selectedIncidentId={62}
        selectedDetail={{
          incident: { incident_id: 62, incident_key: 'INC-62', title: 'Booking unavailable', service_name: 'booking-service', severity: 'CRITICAL', status: 'OPEN', source: 'AUTO_DETECTED', allowed_transitions: ['INVESTIGATING', 'RESOLVED'] },
          timeline: [{ ts: '2026-12-26T10:21:52Z', type: 'INCIDENT_STARTED', actor: 'health-monitor', summary: 'Opened' }],
        }}
        userRole="OPERATOR"
        onRefresh={vi.fn()}
        onSelectIncident={vi.fn()}
        onNavigateModule={onNavMod}
      />,
    );
    expect(screen.getByText('Incident Trend')).toBeInTheDocument();
    expect(screen.getByText('Severity Distribution')).toBeInTheDocument();
    expect(screen.queryByText('Resolution Duration Trend')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Investigate$/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Resolve Incident/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Root Cause/i }));
    expect(onNavMod).toHaveBeenCalledWith('rca', 62);
    fireEvent.click(screen.getByRole('button', { name: /View Evidence/i }));
    expect(onNavMod).toHaveBeenCalledWith('evidence', 62);
  });

  it('renders simplified 6-section AnomalyTimelinePage KPIs, 2 supporting charts, table, and drawer', () => {
    const onOpenInc = vi.fn();
    const onOpenRca = vi.fn();
    const onOpenEv = vi.fn();
    render(
      <AnomalyTimelinePage
        items={[{ anomaly_id: 50, detected_at: '2026-12-26T10:00:00Z', service_name: 'booking-service', metric_or_event_key: 'http_latency_p95', observed_value: 2.1, baseline_value: 0.2, detector_name: 'ZSCORE', severity: 'CRITICAL', data_quality_status: 'VALID', incident_id: 62 }]}
        total={1}
        analytics={{ total: 56, critical: 23, high: 25, affected_services: 5, linked_to_incidents: 56, by_severity: { CRITICAL: 23 }, by_service: [{ service_name: 'booking-service', count: 18 }] }}
        timeline={{ service: 'booking-service', metric_key: 'http_latency_p95', unit: 's', source_available: true, points: [{ ts: '10:00', value: 2.1 }], markers: [] }}
        services={[{ service_id: 4, name: 'booking-service' }]}
        filters={{ severity: 'ALL', range: 'ALL', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        selectedDetail={{
          anomaly: { anomaly_id: 50, service_name: 'booking-service', metric_or_event_key: 'http_latency_p95', detector_name: 'ZSCORE', observed_value: 2.1, baseline_value: 0.2, severity: 'CRITICAL', data_quality_status: 'VALID', explanation: 'Latency exceeded baseline.' },
          deviation: 1.9,
          incident: { incident_id: 62, incident_key: 'INC-62' },
        }}
        onOpenIncident={onOpenInc}
        onOpenRca={onOpenRca}
        onOpenEvidence={onOpenEv}
      />,
    );
    expect(screen.getByTestId('anomaly-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText('Anomalies by Service')).toBeInTheDocument();
    expect(screen.getByText('Severity Distribution')).toBeInTheDocument();
    expect(screen.queryByText(/Run Detection/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Train Models/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Incident #62/i }));
    expect(onOpenInc).toHaveBeenCalledWith(62);
    fireEvent.click(screen.getByRole('button', { name: /View Evidence/i }));
    expect(onOpenEv).toHaveBeenCalledWith(62);
    fireEvent.click(screen.getByRole('button', { name: /View Root Cause/i }));
    expect(onOpenRca).toHaveBeenCalledWith(62);
  });

  it('renders simplified 7-section RcaDashboardPage KPIs, uncertainty, focused map, RBAC, and actions', () => {
    const onNav = vi.fn();
    const onRun = vi.fn();
    const onOpenEv = vi.fn();
    const onSelectVer = vi.fn();
    const { rerender } = render(
      <RcaDashboardPage
        incidents={[{ incident_id: 65, incident_key: 'INC-65', title: 'High latency', service_name: 'booking-service', severity: 'CRITICAL', status: 'OPEN' }]}
        incidentsTotal={1}
        filters={{ q: '', limit: 15, offset: 0 }}
        onFiltersChange={vi.fn()}
        selectedIncidentId={65}
        onSelectIncident={vi.fn()}
        context={{
          incident: { incident_id: 65, incident_key: 'INC-65', title: 'High latency', service_name: 'booking-service', severity: 'CRITICAL', status: 'OPEN', started_at: '2026-12-26T10:30:00Z' },
          first_abnormal_observed_at: '2026-12-26T10:29:00Z',
          first_abnormal_source: 'ANOMALY',
          missing_evidence_count: 2,
          diagnosis_status: 'UNCERTAIN',
          analysis: { analysis_id: 'RCA-TEST1', iteration_no: 2, analysis_status: 'COMPLETED', ranking_version: 'ranker-v1.1', graph_version: 'graph-v1.0', timings_json: { total_ms: 1920 }, explanation_json: { claims: { OBSERVED_FACT: ['Observed high latency'], CORRELATION: [], HYPOTHESIS: ['Rank #1'] }, limitations: ['Scores are heuristic.'] }, created_by: 'op', created_at: '2026-12-26T10:34:00Z' },
          candidates: [
            { candidate_id: 1, cause_code: 'DB_POOL_EXHAUSTION:booking-service', cause_category: 'DB_POOL_EXHAUSTION', service_name: 'booking-service', rank_position: 1, raw_score: 1.8, probability: null, belief_provenance: 'HEURISTIC_SCORE', evidence_coverage: 0.5, causal_status: 'CORRELATED', is_tied: true, is_dependency_only: false, supporting_evidence_json: [{ explanation: 'Pool high' }], contradicting_evidence_json: [], missing_evidence_json: [{ explanation: 'No Loki log' }], description: 'Pool pressure' },
          ],
          history: [
            { analysis_id: 'RCA-TEST1', iteration_no: 2, analysis_status: 'COMPLETED', ranking_version: 'ranker-v1.1', created_at: '2026-12-26T10:34:00Z' },
            { analysis_id: 'RCA-TEST0', iteration_no: 1, analysis_status: 'INSUFFICIENT_EVIDENCE', ranking_version: 'ranker-v1.1', created_at: '2026-12-26T10:31:00Z' },
          ],
          history_total: 2,
          evidence_items: [{ evidence_id: 11, source_type: 'METRIC', stance: 'SUPPORTING', service_name: 'booking-service', metric_name: 'db_pool_utilization', summary_redacted: 'Pool high', observed_at: '2026-12-26T10:33:00Z' }],
          evidence_counts: { SUPPORTING: 1, CONTRADICTING: 0, MISSING: 0, NEUTRAL: 0 },
          diagnostic_summary: { session_id: 'DIAG-1', probes_executed: 2, stopping_reason: 'MAX_PROBES_REACHED' },
          recommendations: [],
          dependency_graph: {
            node_count: 9,
            edge_count: 18,
            cycles: [['catalog-service', 'booking-service']],
            nodes: [{ name: 'api-gateway' }, { name: 'booking-service' }, { name: 'mysql-db' }, { name: 'frontend' }],
            edges: [{ source: 'api-gateway', target: 'booking-service', relationship_kind: 'STATIC' }, { source: 'booking-service', target: 'mysql-db', relationship_kind: 'STATIC' }],
          },
          suspected_services: ['booking-service'],
        }}
        userRole="VIEWER"
        onNavigate={onNav}
        onOpenEvidence={onOpenEv}
        onRunAnalysis={onRun}
        onSelectVersion={onSelectVer}
      />,
    );
    expect(screen.getByTestId('rca-kpi-grid').children).toHaveLength(5);
    expect(screen.getAllByText('Multiple Possible Causes').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Multiple causes remain possible/i)).toBeInTheDocument();
    expect(screen.getByText(/Database Connection Pool Exhaustion/i)).toBeInTheDocument();
    expect(screen.queryByText(/initial_entropy_bits/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Export JSON/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Compare Analysis/i)).not.toBeInTheDocument();
    // Focused dependency map shows 3 connected nodes, not unrelated frontend
    expect(screen.getByText(/Showing 3 of 9 services/i)).toBeInTheDocument();
    // VIEWER has Run Analysis disabled
    screen.getAllByRole('button', { name: /Run Analysis/i }).forEach((btn) => expect(btn).toBeDisabled());
    fireEvent.click(screen.getByRole('button', { name: /View All Evidence/i }));
    expect(onOpenEv).toHaveBeenCalledWith(65, 'RCA-TEST1', 1);
    fireEvent.click(screen.getByRole('button', { name: /Active Diagnostics/i }));
    expect(onNav).toHaveBeenCalledWith('diagnostics', 65);
    // Analysis version selector loads saved version on demand
    fireEvent.click(screen.getByRole('button', { name: /Analysis Versions/i }));
    fireEvent.change(screen.getByLabelText('Analysis version'), { target: { value: 'RCA-TEST0' } });
    expect(onSelectVer).toHaveBeenCalledWith('RCA-TEST0');

    rerender(
      <RcaDashboardPage
        incidents={[]}
        incidentsTotal={0}
        filters={{ limit: 15, offset: 0 }}
        onFiltersChange={vi.fn()}
        selectedIncidentId={65}
        context={{ incident: { incident_id: 65, incident_key: 'INC-65', service_name: 'booking-service' }, candidates: [], history: [], evidence_items: [], evidence_counts: {}, dependency_graph: { nodes: [], edges: [], cycles: [] } }}
        userRole="OPERATOR"
        onRunAnalysis={onRun}
      />,
    );
    expect(screen.getAllByText('Analysis Not Started').length).toBeGreaterThanOrEqual(1);
    fireEvent.click(screen.getAllByRole('button', { name: /Run Analysis/i })[0]);
    expect(onRun).toHaveBeenCalledWith(65);
  });

  it('renders simplified 6-section EvidenceExplorerPage KPIs, 5 tabs, incident summary, and drawer', () => {
    const onNav = vi.fn();
    const onSelectEv = vi.fn();
    const onTrace = vi.fn();
    const onFilter = vi.fn();
    render(
      <EvidenceExplorerPage
        items={[{ evidence_id: 145, observed_at: '2026-12-26T10:33:50Z', service_name: 'api-gateway', incident_id: 65, source_type: 'TRACE', external_system: 'TEMPO', summary_redacted: 'Slow span detected', metric_value: 1.2, unit: 's', stance: 'SUPPORTING', data_quality_status: 'VALID', is_available: true, trace_id: '7aa3a8c23859e68eb267e807a3633bda' }]}
        total={1}
        summary={{ total: 148, available_count: 147, unavailable_count: 1, metric_count: 67, log_count: 0, trace_count: 27, additional_count: 54, missing_requirements_count: 42 }}
        incidents={[{ incident_id: 65, title: 'High latency' }]}
        incidentContext={{
          incident: { incident_id: 65, title: 'High latency', service_name: 'api-gateway', started_at: '2026-12-26T10:30:00Z' },
          first_abnormal_observed_at: '2026-12-26T10:29:00Z',
          analysis: { analysis_id: 'RCA-1', analysis_status: 'COMPLETED' },
          candidates: [{ cause_code: 'DB_POOL_EXHAUSTION:api-gateway', cause_category: 'DB_POOL_EXHAUSTION', service_name: 'api-gateway', rank_position: 1, is_tied: false }],
        }}
        services={[{ service_id: 1, name: 'api-gateway' }]}
        filters={{ q: '', incident_id: '65', service_id: '', source_type: 'ALL', external_system: 'ALL', stance: 'ALL', range: 'ALL', sort_by: 'observed_at', sort_dir: 'desc', limit: 25, offset: 0 }}
        onFiltersChange={onFilter}
        selectedDetail={{ evidence: { evidence_id: 145, source_type: 'TRACE', external_system: 'TEMPO', service_name: 'api-gateway', incident_id: 65, stance: 'SUPPORTING', summary_redacted: 'Slow span detected', trace_id: '7aa3a8c23859e68eb267e807a3633bda', observed_at: '2026-12-26T10:33:50Z', collected_at: '2026-12-26T10:33:51Z' }, availability_state: 'AVAILABLE', grafana_links: { dashboard_url: 'http://127.0.0.1:3000/d/cinebook-app-obs' } }}
        traceCorrelation={{ trace_id: '7aa3a8c23859e68eb267e807a3633bda', tempo_available: true, loki_available: true, trace: { is_incomplete: true, spans: [{ span_id: 's1', depth: 0, service_name: 'api-gateway', operation_name: 'GET /book', duration_ms: 120, is_error: false }] } }}
        onSelectEvidence={onSelectEv}
        onCorrelateTrace={onTrace}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByTestId('evidence-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText('148')).toBeInTheDocument();
    expect(screen.getByText('54')).toBeInTheDocument(); // Additional Evidence = 148 - (67+0+27)
    expect(screen.getByText('CONNECTED')).toBeInTheDocument();
    expect(screen.getByText(/Incident #65: High latency/i)).toBeInTheDocument();
    expect(screen.getByText(/Database Connection Pool Exhaustion/i)).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /Unified Timeline/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Evidence by Service/i)).not.toBeInTheDocument();
    expect(screen.getAllByRole('tab')).toHaveLength(5);
    fireEvent.click(screen.getByRole('tab', { name: /Additional Evidence/i }));
    expect(onFilter).toHaveBeenCalledWith(expect.objectContaining({ source_type: 'ADDITIONAL', offset: 0 }));
    fireEvent.click(screen.getByRole('button', { name: /View Details/i }));
    expect(onSelectEv).toHaveBeenCalledWith(145);
    fireEvent.click(screen.getByRole('button', { name: /Load Span Tree/i }));
    expect(onTrace).toHaveBeenCalledWith('7aa3a8c23859e68eb267e807a3633bda');
    fireEvent.click(screen.getByRole('button', { name: /View Root Cause/i }));
    expect(onNav).toHaveBeenCalledWith('rca', 65);
    fireEvent.click(screen.getByRole('button', { name: /View Incident/i }));
    expect(onNav).toHaveBeenCalledWith('incidents', 65);
  });

  it('renders simplified 6-section ActiveDiagnosticsPage KPIs, checks, before/after, RBAC, and drawer', () => {
    const onRun = vi.fn();
    const onNav = vi.fn();
    const { rerender } = render(
      <ActiveDiagnosticsPage
        incidents={[{ incident_id: 65, incident_key: 'INC-65', title: 'High latency', service_name: 'booking-service', severity: 'CRITICAL' }]}
        selectedIncidentId={65}
        probes={[
          { probe_code: 'probe_service_health', name: 'Service health', adapter_type: 'HTTP_HEALTH', purpose: 'Check health' },
          { probe_code: 'probe_hikari_pool', name: 'Hikari pool', adapter_type: 'PROMETHEUS', purpose: 'Check DB pool' },
          { probe_code: 'probe_exception_logs', name: 'Exception logs', adapter_type: 'LOKI', purpose: 'Check logs' },
        ]}
        uncertainty={{ target_service: 'booking-service', belief_provenance: 'HEURISTIC', beliefs: { 'DB_POOL_EXHAUSTION:booking-service': 0.52 }, uncertainty: { entropy_bits: 1.62 } }}
        utilities={{
          selection_status: 'SELECTED',
          selected_probe_code: 'probe_hikari_pool',
          likelihood_version: 'likelihood-v1.0',
          probes: [
            { probe_code: 'probe_service_health', eligible: true },
            { probe_code: 'probe_hikari_pool', eligible: true },
            { probe_code: 'probe_exception_logs', eligible: false, exclusion_reason: 'Loki unavailable' },
          ],
        }}
        history={[{ session_id: 'DIAG-1', probes_executed: 1 }]}
        sessionDetail={{
          session: { session_id: 'DIAG-1', status: 'COMPLETED', strategy: 'IG_OVER_COST', stopping_reason: 'MAX_PROBES_REACHED', belief_provenance: 'HEURISTIC', initial_entropy_bits: 1.62, final_entropy_bits: 0.91, probes_executed: 1, total_cost_spent: 1.0, initial_beliefs_json: { 'DB_POOL_EXHAUSTION:booking-service': 0.52 }, final_beliefs_json: { 'DB_POOL_EXHAUSTION:booking-service': 0.78 } },
          executions: [{ execution_id: 7, probe_code: 'probe_service_health', target_service: 'booking-service', outcome_label: 'NORMAL', exec_status: 'COMPLETED', duration_ms: 42.5, entropy_before_bits: 1.62, entropy_after_bits: 0.91, evidence_id: 145, summary_redacted: 'Service healthy', executed_at: '2026-12-26T10:34:00Z' }],
        }}
        userRole="VIEWER"
        onRunDiagnostics={onRun}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByTestId('diag-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText('2')).toBeInTheDocument(); // 2 eligible of 3 registered
    expect(screen.getAllByText(/Database Connection Pool Check/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('RECOMMENDED')).toBeInTheDocument();
    expect(screen.getByText('UNAVAILABLE')).toBeInTheDocument();
    expect(screen.getByText('Loki unavailable')).toBeInTheDocument();
    expect(screen.getByText(/52.0%/i)).toBeInTheDocument();
    expect(screen.getByText(/78.0%/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run Diagnostics/i })).toBeDisabled(); // VIEWER disabled
    // Collapsed Research Details present
    expect(screen.getByText(/Research Details \(collapsed by default\)/i)).toBeInTheDocument();
    // Drawer opens on View Details
    fireEvent.click(screen.getAllByRole('button', { name: /View Details/i })[0]);
    expect(screen.getByText(/EVD-145/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Evidence/i }));
    expect(onNav).toHaveBeenCalledWith('evidence', 65);

    // Missing RCA state
    rerender(
      <ActiveDiagnosticsPage
        incidents={[{ incident_id: 99, title: 'New inc' }]}
        selectedIncidentId={99}
        probes={[]}
        missingRca
        userRole="OPERATOR"
        onRunDiagnostics={onRun}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByText(/Root-cause analysis is required before this investigation can begin/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run Diagnostics/i })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /Open Root-Cause Analysis/i }));
    expect(onNav).toHaveBeenCalledWith('rca', 99);
  });

  it('renders simplified 5-section BehavioralValidationPage KPIs, table, violations, RBAC, and drawer', () => {
    const onEvalAll = vi.fn();
    const onEvalOne = vi.fn();
    const onNav = vi.fn();
    render(
      <BehavioralValidationPage
        invariants={[
          { invariant_code: 'INV-01', name: 'Booking consistency', primary_service: 'booking-service', severity: 'HIGH', availability: 'RO_DB_VIEW', description: 'Booking record must exist after payment.' },
          { invariant_code: 'INV-06', name: 'Internal API protection', primary_service: 'api-gateway', severity: 'CRITICAL', availability: 'LIVE_API', description: 'Gateway must block internal routes.' },
          { invariant_code: 'INV-08', name: 'Showtime overlap', primary_service: 'catalog-service', severity: 'HIGH', availability: 'LIVE_API', description: 'No overlapping showtimes.' },
          { invariant_code: 'INV-09', name: 'Review validation', primary_service: 'booking-service', severity: 'LOW', availability: 'LIVE_API', description: 'Ratings must stay in bounds.' },
        ]}
        evaluations={[
          { evaluation_id: 1, invariant_code: 'INV-01', service_name: 'booking-service', status: 'FAILED', severity: 'HIGH', source_type: 'FIXTURE', data_quality: 'VALID', observed_summary: 'booking_record_exists=False', incident_id: 42, evaluated_at: '2026-12-26T15:17:50Z', duration_ms: 12 },
          { evaluation_id: 2, invariant_code: 'INV-06', service_name: 'api-gateway', status: 'PASSED', severity: 'CRITICAL', source_type: 'LIVE_API', data_quality: 'VALID', observed_summary: 'gateway_internal_http_status=404', evaluated_at: '2026-12-26T15:17:48Z', duration_ms: 30 },
          { evaluation_id: 3, invariant_code: 'INV-08', service_name: 'catalog-service', status: 'INSUFFICIENT_EVIDENCE', severity: 'HIGH', source_type: 'LIVE_API', data_quality: 'MISSING', observed_summary: 'Required field showtime_intervals is missing.', evaluated_at: '2026-12-26T15:17:49Z', duration_ms: 15 },
        ]}
        violations={[
          { evaluation_id: 1, invariant_code: 'INV-01', service_name: 'booking-service', status: 'FAILED', severity: 'HIGH', source_type: 'FIXTURE', observed_summary: 'booking_record_exists=False', incident_id: 42, evaluated_at: '2026-12-26T15:17:50Z' },
        ]}
        schedulerStatus={{ enabled: true, running: true }}
        userRole="OPERATOR"
        onEvaluateAll={onEvalAll}
        onEvaluateOne={onEvalOne}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByTestId('bv-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText('Auto-validation ACTIVE')).toBeInTheDocument();
    // Total=4, Passed=1, Failed=1, Insufficient=1, Not Evaluated=1
    expect(screen.getByText(/2\/4 conclusive/i)).toBeInTheDocument();
    expect(screen.getByText(/1 rule\(s\) have insufficient evidence/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Run Validation/i }));
    expect(onEvalAll).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getAllByRole('button', { name: /View Details/i })[0]);
    expect(screen.getByRole('dialog', { name: /Validation rule details/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Evidence/i }));
    expect(onNav).toHaveBeenCalledWith('evidence', 42);
  });

  it('renders simplified 6-section RecommendationsSimplifiedPage KPIs, SIMULATION_ONLY, RBAC, and drawer', () => {
    const onGen = vi.fn();
    const onNav = vi.fn();
    render(
      <RecommendationsSimplifiedPage
        recommendations={[
          { action_id: 17, incident_id: 65, rca_analysis_id: 'RCA-1', action_code: 'inspect_db_pool', target_service_name: 'booking-service', execution_mode: 'SIMULATION_ONLY', status: 'RECOMMENDED', risk_level: 'LOW', blast_radius_status: 'BOUNDED', blast_radius_json: { affected_services: ['booking-service'] }, policy_decision: 'ALLOW', policy_reason: 'Safe read-only check', approval_required: true, explanation: 'Inspect pool usage before disruptive change.', required_additional_evidence_json: ['Pool metrics'], created_at: '2026-12-26T10:35:00Z' },
          { action_id: 18, incident_id: 66, action_code: 'restart_service_sim', target_service_name: 'payment-service', execution_mode: 'SIMULATION_ONLY', status: 'BLOCKED', risk_level: 'HIGH', blast_radius_status: 'UNKNOWN', policy_decision: 'DENY', policy_reason: 'High risk', approval_required: true, explanation: 'Requires approval.', created_at: '2026-12-26T10:36:00Z' },
        ]}
        approvals={[{ approval_id: 5, approval_uid: 'APR-5', action_id: 17, incident_id: 65, status: 'PENDING' }]}
        actions={[{ action_code: 'inspect_db_pool', reversibility: 'FULLY_REVERSIBLE' }]}
        incidents={[{ incident_id: 65, title: 'High latency', service_name: 'booking-service' }]}
        selectedIncidentId={65}
        incidentContext={{
          incident: { incident_id: 65, title: 'High latency', service_name: 'booking-service', severity: 'CRITICAL' },
          diagnosis_status: 'CORRELATED_LEAD',
          analysis: { analysis_id: 'RCA-1', analysis_status: 'COMPLETED' },
          candidates: [{ cause_category: 'DB_POOL_EXHAUSTION', service_name: 'booking-service' }],
        }}
        userRole="VIEWER"
        onGenerateRecommendation={onGen}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByTestId('rec-kpi-grid').children).toHaveLength(5);
    expect(screen.getAllByText('SIMULATION_ONLY').length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByRole('button', { name: /Simulate/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Approve/i })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Generate Recommendation/i })).toBeDisabled(); // VIEWER
    fireEvent.click(screen.getAllByRole('button', { name: /View Details/i })[0]);
    expect(screen.getByRole('dialog', { name: /Recommendation details/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Approval Status/i }));
    expect(onNav).toHaveBeenCalledWith('approvals', 66);
  });

  it('renders simplified 5-section ApprovalCenterPage KPIs, Review drawer, confirm step, SoD, and expiry', async () => {
    const onApprove = vi.fn().mockResolvedValue(undefined);
    const onReject = vi.fn().mockResolvedValue(undefined);
    const futureIso = new Date(Date.now() + 15 * 60 * 1000).toISOString();
    const pastIso = new Date(Date.now() - 15 * 60 * 1000).toISOString();
    render(
      <ApprovalCenterPage
        approvals={[
          { approval_id: 21, approval_uid: 'APR-21', action_id: 17, incident_id: 65, status: 'PENDING', requested_by: 'op-1', expires_at: futureIso, created_at: '2026-12-26T15:00:00Z' },
          { approval_id: 22, approval_uid: 'APR-22', action_id: 18, incident_id: 66, status: 'PENDING', requested_by: 'approver-1', expires_at: pastIso, created_at: '2026-12-26T14:00:00Z' },
          { approval_id: 23, approval_uid: 'APR-23', action_id: 19, incident_id: 67, status: 'APPROVED', requested_by: 'op-1', decided_by: 'approver-1', rationale: 'Safe', expires_at: futureIso, decided_at: '2026-12-26T14:30:00Z', created_at: '2026-12-26T14:15:00Z' },
          { approval_id: 24, approval_uid: 'APR-24', action_id: 20, incident_id: 68, status: 'REJECTED', requested_by: 'op-1', decided_by: 'approver-1', rationale: 'Too risky', expires_at: futureIso, decided_at: '2026-12-26T14:25:00Z', created_at: '2026-12-26T14:10:00Z' },
        ]}
        recommendations={[
          { action_id: 17, action_code: 'inspect_db_pool', target_service_name: 'booking-service', risk_level: 'LOW', execution_mode: 'SIMULATION_ONLY', explanation: 'Inspect pool.' },
          { action_id: 18, action_code: 'restart_sim', target_service_name: 'payment-service', risk_level: 'HIGH', execution_mode: 'SIMULATION_ONLY', explanation: 'Expired high risk.' },
        ]}
        userRole="APPROVER"
        currentUsername="approver-1"
        onApprove={onApprove}
        onReject={onReject}
      />,
    );
    expect(screen.getByTestId('ac-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText('1 Pending')).toBeInTheDocument(); // #22 past expiry -> EXPIRED!
    expect(screen.queryByRole('button', { name: /Simulate/i })).not.toBeInTheDocument();
    // Open Review on valid pending request #21 (sorted first above history)
    fireEvent.click(screen.getAllByRole('button', { name: /^Review$/i })[0]);
    expect(screen.getByRole('dialog', { name: /Approval request review/i })).toBeInTheDocument();
    // Reject disabled without comment
    expect(screen.getByRole('button', { name: /^Reject$/i })).toBeDisabled();
    // Explicit confirmation before approve
    fireEvent.click(screen.getByRole('button', { name: /^Approve$/i }));
    expect(onApprove).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: /Confirm Approve/i }));
    await waitFor(() => expect(onApprove).toHaveBeenCalledWith(21, 'Approved via Approval Center.'));
  });

  it('renders simplified 6-section RecoveryVerificationPage KPIs, before/after, checklist, SIMULATION_ONLY, and drawer', () => {
    const onNav = vi.fn();
    render(
      <RecoveryVerificationPage
        records={[
          {
            execution: { rec_execution_id: 1, execution_uid: 'EXE-101', action_id: 17, incident_id: 65, execution_mode: 'SIMULATION_ONLY', scenario: 'SIMULATED_SUCCESS', status: 'SIMULATED_COMPLETED', rollback_outcome: 'NONE', duration_ms: 84, simulated_post_state_json: { service_up: 1, error_rate: 0.01, invariants_state: 'INSUFFICIENT_EVIDENCE' }, result_summary: 'Simulated ok', started_at: '2026-12-26T15:00:00Z' },
            verification: { verification_id: 11, status: 'VERIFIED_SUCCESS', observation_kind: 'SIMULATED_VERIFICATION', health_check_passed: true, metrics_stable: true, invariants_passed: null, details_json: { invariants_state: 'INSUFFICIENT_EVIDENCE' }, summary: 'Simulated health & metrics recovered.', verified_at: '2026-12-26T15:00:01Z' },
            action_code: 'inspect_db_pool',
            target_service_name: 'booking-service',
          },
          {
            execution: { rec_execution_id: 2, execution_uid: 'EXE-102', action_id: 18, incident_id: 66, execution_mode: 'SIMULATION_ONLY', scenario: 'SIMULATED_FAILURE', status: 'SIMULATED_FAILED', rollback_outcome: 'ROLLED_BACK', duration_ms: 50, simulated_post_state_json: { service_up: 0, error_rate: 0.5 }, result_summary: 'Failed', started_at: '2026-12-26T14:00:00Z' },
            verification: null,
            action_code: 'restart_sim',
            target_service_name: 'payment-service',
          },
        ]}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByTestId('rv-kpi-grid').children).toHaveLength(5);
    expect(screen.getAllByText('SIMULATION_ONLY').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/This result was generated in simulation mode/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Verification Checklist')).toBeInTheDocument();
    expect(screen.getAllByText('INSUFFICIENT_EVIDENCE').length).toBeGreaterThanOrEqual(1); // behavioral missing NOT passed!
    fireEvent.click(screen.getAllByRole('button', { name: /View Details/i })[0]);
    expect(screen.getByRole('dialog', { name: /Recovery verification details/i })).toBeInTheDocument();
    expect(screen.getByText(/NO \(SIMULATION_ONLY\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Audit History/i }));
    expect(onNav).toHaveBeenCalledWith('audit', 65);
  });

  it('renders simplified 5-section AuditHistoryPage KPIs, integrity check, table, RBAC, and drawer', () => {
    const onVerify = vi.fn();
    const onNav = vi.fn();
    render(
      <AuditHistoryPage
        items={[
          { audit_id: 916, created_at: '2026-12-26T15:17:50Z', actor_id: 'phase9-approver', actor_role: 'APPROVER', entity_type: 'approval', entity_id: '17', event_type: 'APPROVAL_GRANTED', incident_id: 10, outcome: 'APPROVED', metadata_redacted: { rationale: 'Reviewed' } },
          { audit_id: 915, created_at: '2026-12-26T15:17:40Z', actor_id: 'system-agent', actor_role: 'SYSTEM_AGENT', entity_type: 'incident', entity_id: '65', event_type: 'INCIDENT_OPENED', incident_id: 65, outcome: 'SUCCESS', metadata_redacted: {} },
        ]}
        total={916}
        summary={{ total: 916, success_count: 525, failed_count: 47, system_count: 172, user_count: 744, by_module: { approval: 20, incident: 80 } }}
        chainState={{ status: 'INTEGRITY_ISSUE', result: { intact: false, checked_count: 916, first_broken_id: 548 }, checkedAt: '2026-12-26T15:20:00Z' }}
        filters={{ q: '', actor_id: '', entity_type: 'ALL', outcome: 'ALL', actor_kind: 'ALL', range: 'ALL', sort_dir: 'desc', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        userRole="ADMIN"
        onVerifyIntegrity={onVerify}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByTestId('ah-kpi-grid').children).toHaveLength(5);
    expect(screen.getByText('916')).toBeInTheDocument();
    expect(screen.getByText(/INTEGRITY_ISSUE \(first broken #548\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Recovery request approved/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Delete/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Edit/i })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Verify Integrity/i }));
    expect(onVerify).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getAllByRole('button', { name: /View Details/i })[0]);
    expect(screen.getByRole('dialog', { name: /Audit event details/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Incident/i }));
    expect(onNav).toHaveBeenCalledWith('incidents', 10);
  });
});
