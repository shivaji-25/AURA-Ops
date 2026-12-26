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

  it('never displays UNKNOWN services as healthy on OverviewPage', () => {
    const services = [
      { service_id: 1, name: 'api-gateway', health_status: 'UP', port: 8080 },
      { service_id: 8, name: 'frontend', health_status: 'UNKNOWN', port: 80 },
      { service_id: 9, name: 'mysql-db', health_status: 'UNKNOWN', port: 3307 },
    ];
    render(
      <OverviewPage
        data={{
          services,
          incidents: [{ incident_id: 1, title: 'Test', severity: 'HIGH', status: 'OPEN' }],
          incidentsTotal: 58,
          anomalies: [],
          anomaliesTotal: 48,
          invariantsSummary: { total_registered: 11, live_conclusive_count: 1, conclusive_coverage_pct: 9.09, ro_evidence_enabled: true },
          approvals: [],
          telemetryOverview: null,
          healthStatus: { status: 'ok', dependencies: { mysql: 'ok', prometheus: 'ok', loki: 'ok', tempo: 'ok' } },
        }}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByText('1 / 3')).toBeInTheDocument();
    expect(screen.getByText(/58 total/i)).toBeInTheDocument();
    expect(screen.getByText('48')).toBeInTheDocument();
    expect(screen.getByText('9.09%')).toBeInTheDocument();
    expect(screen.getAllByText(/Telemetry unavailable or insufficient data/i).length).toBe(6);
    expect(screen.getAllByText('UNKNOWN').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('System Dependencies')).toBeInTheDocument();
    expect(screen.getByText('No pending approvals')).toBeInTheDocument();
  });

  it('distinguishes Loki unavailable from zero application errors in Recent Application Errors card', () => {
    const baseData = {
      services: [{ service_id: 1, name: 'api-gateway', health_status: 'UP', port: 8080 }],
      incidents: [],
      incidentsTotal: 0,
      anomalies: [],
      anomaliesTotal: 0,
      invariantsSummary: { total_registered: 11, live_conclusive_count: 1, conclusive_coverage_pct: 9.09 },
      approvals: [],
      healthStatus: { status: 'ok', dependencies: { mysql: 'ok', prometheus: 'ok', loki: 'down', tempo: 'ok' } },
    };
    const { rerender } = render(
      <OverviewPage
        data={{ ...baseData, telemetryOverview: { source_available: { prometheus: true, loki: false, tempo: true, grafana: true }, recent_errors: [], series: {} } }}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByText('Log data unavailable')).toBeInTheDocument();

    rerender(
      <OverviewPage
        data={{ ...baseData, telemetryOverview: { source_available: { prometheus: true, loki: true, tempo: true, grafana: true }, loki_status: 'UP', recent_errors: [], series: {} } }}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByText(/No matching ERROR logs in the selected window/i)).toBeInTheDocument();

    rerender(
      <OverviewPage
        data={{ ...baseData, telemetryOverview: { source_available: { prometheus: true, loki: true, tempo: true, grafana: true }, loki_status: 'QUERY_FAILED', recent_errors: [], series: {} } }}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByText('Log query failed')).toBeInTheDocument();
  });

  it('renders all 8 KPI cards, Recent Incidents, Recent Anomalies, and Backend Unreachable alert on OverviewPage', () => {
    render(
      <OverviewPage
        data={{ services: [] }}
        overviewSummary={{
          services: { total: 9, healthy: 6, down: 3, degraded: 0, recovering: 0, unknown: 0 },
          incidents: { total: 63, active: 12, active_critical: 4 },
          anomalies: { total: 52, active: 8 },
          invariants: { total_registered: 11, live_conclusive_count: 2, conclusive_coverage_pct: 18.18 },
          approvals: { pending: 1 },
        }}
        overviewActivity={{
          recent_incidents: [{ incident_id: 99, service_name: 'booking-service', severity: 'CRITICAL', status: 'OPEN', started_at: '2026-12-26T10:00:00Z' }],
          recent_anomalies: [{ anomaly_id: 77, service_name: 'api-gateway', metric_or_event_key: 'http_latency_p95', detector_name: 'ZSCORE', observed_value: 1.82, severity: 'HIGH', detected_at: '2026-12-26T10:00:00Z' }],
          pending_approvals: [{ approval_id: 5, action_code: 'RESTART_SERVICE', target_service: 'booking-service', risk_level: 'MEDIUM', created_at: '2026-12-26T10:00:00Z' }],
          totals: { open_incidents: 12, pending_approvals: 1 },
        }}
        backendUnavailable={true}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByRole('alert')).toHaveTextContent(/Backend connection lost/i);
    expect(screen.getByText('Total Services')).toBeInTheDocument();
    expect(screen.getByText('Down Services')).toBeInTheDocument();
    expect(screen.getByText('Degraded Services')).toBeInTheDocument();
    expect(screen.getByText('Active Incidents')).toBeInTheDocument();
    expect(screen.getByText('18.18%')).toBeInTheDocument();
    expect(screen.getByText('#99')).toBeInTheDocument();
    expect(screen.getByText('http_latency_p95')).toBeInTheDocument();
    expect(screen.getByText('RESTART_SERVICE')).toBeInTheDocument();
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

  it('renders ServiceHealthPage summary cards, filters, dependency graph, and 8-tab detail panel', () => {
    const items = [
      { service_id: 1, name: 'api-gateway', service_type: 'GATEWAY', port: 8080, criticality_tier: 'CRITICAL', health_status: 'UP', cpu_pct: 0.02, heap_mb: 53.3, req_rate: 0.06, p95_ms: 8.2, error_ratio_pct: 0.0, active_incidents: 0 },
      { service_id: 8, name: 'frontend', service_type: 'FRONTEND', port: 80, criticality_tier: 'HIGH', health_status: 'UNKNOWN', cpu_pct: null, heap_mb: null, req_rate: null, p95_ms: null, error_ratio_pct: null, active_incidents: 0 },
    ];
    const onSelect = vi.fn();
    render(
      <ServiceHealthPage
        services={items}
        healthSummary={{ counts: { total: 2, healthy: 1, degraded: 0, down: 0, unknown: 1 }, items }}
        graph={{ edges: [{ source: 'frontend', target: 'api-gateway', protocol: 'HTTP' }] }}
        onRefresh={vi.fn()}
        onSelectService={onSelect}
      />,
    );
    expect(screen.getByText('Total Services')).toBeInTheDocument();
    expect(screen.getByText('Interactive Service Dependency Graph (2 nodes, 1 edges)')).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText(/search service/i), { target: { value: 'gateway' } });
    expect(screen.getByText(/Monitored CineBook Components \(1 \/ 2\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /cards/i }));
    expect(screen.getByText(/Req\/s: 0.06/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^graph$/i }));
    fireEvent.click(screen.getByRole('button', { name: /^table$/i }));
    fireEvent.click(screen.getByRole('button', { name: /view details/i }));
    expect(onSelect).toHaveBeenCalledWith(1);
  });

  it('renders 8-tab ServiceHealthPage details incl. Dependencies, Logs search, and Health History', () => {
    const svc = { service_id: 1, name: 'api-gateway', service_type: 'GATEWAY', port: 8080, criticality_tier: 'CRITICAL', health_status: 'UP', upstream_services: ['frontend'], downstream_services: ['booking-service'] };
    render(
      <ServiceHealthPage
        services={[svc]}
        healthSummary={{ counts: { total: 1, healthy: 1, degraded: 0, down: 0, unknown: 0 }, items: [svc] }}
        graph={{ edges: [] }}
        selectedDetail={{
          service: svc,
          dependency_health: {
            upstream: [{ name: 'frontend', health_status: 'UP' }],
            downstream: [{ name: 'booking-service', health_status: 'DOWN' }],
            potential_impact: { affected_dependencies: [{ service: 'booking-service' }] },
          },
          logs: {
            source_available: true,
            entries: [
              { observed_at: '2026-12-26T10:00:00Z', severity: 'ERROR', trace_id: 'abc123', message: 'Booking upstream timeout' },
              { observed_at: '2026-12-26T10:00:01Z', severity: 'INFO', trace_id: null, message: 'Health probe OK' },
            ],
          },
          health_history: [
            { audit_id: 101, previous_status: 'UP', new_status: 'DOWN', health_source: 'prometheus_target', downtime_seconds: null, health_reason: 'Connection refused', incident_id: 55, observed_at: '2026-12-26T09:58:00Z' },
          ],
          scrape_availability_history: { label: 'SCRAPE_AVAILABILITY', current_status: 'UP', note: 'Real transitions only.' },
        }}
        onRefresh={vi.fn()}
        onSelectService={vi.fn()}
        onSelectIncident={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /^DEPENDENCIES$/i }));
    expect(screen.getByText(/Potential impact detected/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^LOGS$/i }));
    fireEvent.change(screen.getByPlaceholderText(/search message or trace_id/i), { target: { value: 'abc123' } });
    expect(screen.getByText('Booking upstream timeout')).toBeInTheDocument();
    expect(screen.queryByText('Health probe OK')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /HEALTH HISTORY/i }));
    expect(screen.getByText('Connection refused')).toBeInTheDocument();
    expect(screen.getByText('SCRAPE_AVAILABILITY')).toBeInTheDocument();
  });

  it('renders live failure & recovery notifications and dependency graph potential impact', () => {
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
            impact_map: { frontend: { impact_level: 'POTENTIAL_IMPACT', affected_dependencies: [{ service: 'api-gateway' }] } },
            prometheus_available: true,
          }}
          liveConnection="live"
          graph={{ edges: [{ source: 'frontend', target: 'api-gateway', protocol: 'HTTP' }] }}
          onRefresh={vi.fn()}
          onSelectService={vi.fn()}
        />
      </>,
    );
    expect(screen.getByText(/API Gateway is unavailable/i)).toBeInTheDocument();
    expect(screen.getByText('LIVE 3s')).toBeInTheDocument();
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

  it('renders IncidentMonitoringPage KPIs, filters, empty state, backend alert, and 13-tab details with RBAC', () => {
    const onNavMod = vi.fn();
    const { rerender } = render(
      <IncidentMonitoringPage
        items={[]}
        total={0}
        summary={{ total: 0, open: 0, critical: 0, investigating: 0, resolved: 0, mttr_seconds: null }}
        services={[{ service_id: 1, name: 'api-gateway' }]}
        filters={{ status: 'ALL', severity: 'ALL', source: 'ALL', range: 'ALL', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        backendUnavailable={true}
        userRole="VIEWER"
        onRefresh={vi.fn()}
      />,
    );
    expect(screen.getByRole('alert')).toHaveTextContent(/Backend connection lost/i);
    expect(screen.getByText(/No incidents match/i)).toBeInTheDocument();
    expect(screen.getByText('N/A')).toBeInTheDocument();

    rerender(
      <IncidentMonitoringPage
        items={[{ incident_id: 62, incident_key: 'INC-62', title: 'Booking unavailable', service_name: 'booking-service', category: 'SERVICE_UNAVAILABLE', severity: 'CRITICAL', status: 'OPEN', source: 'AUTO_DETECTED', started_at: '2026-12-26T10:21:52Z', duration_seconds: 120, evidence_count: 2, has_rca: true }]}
        total={1}
        summary={{ total: 1, open: 1, critical: 1, investigating: 0, resolved: 0, mttr_seconds: null, by_severity: { CRITICAL: 1 }, by_source: { AUTO_DETECTED: 1 }, by_service: [{ service_name: 'booking-service', count: 1 }] }}
        services={[{ service_id: 4, name: 'booking-service' }]}
        filters={{ status: 'ALL', severity: 'ALL', source: 'ALL', range: 'ALL', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        selectedIncidentId={62}
        selectedDetail={{
          incident: { incident_id: 62, incident_key: 'INC-62', title: 'Booking unavailable', service_name: 'booking-service', category: 'SERVICE_UNAVAILABLE', severity: 'CRITICAL', status: 'OPEN', source: 'AUTO_DETECTED', created_by: 'health-monitor', allowed_transitions: ['INVESTIGATING'] },
          timeline: [{ ts: '2026-12-26T10:21:52Z', type: 'INCIDENT_STARTED', actor: 'health-monitor', summary: 'Opened' }],
          rca_analyses: [{ analysis_id: 'RCA-1', iteration_no: 1, analysis_status: 'COMPLETED', ranking_version: 'v1.1', graph_version: 'g1' }],
        }}
        userRole="OPERATOR"
        onRefresh={vi.fn()}
        onSelectIncident={vi.fn()}
        onNavigateModule={onNavMod}
      />,
    );
    expect(screen.getByText('Mark INVESTIGATING')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^RCA$/i }));
    fireEvent.click(screen.getByRole('button', { name: /Open Root-Cause Analysis/i }));
    expect(onNavMod).toHaveBeenCalledWith('rca', 62);
  });

  it('renders AnomalyTimelinePage KPIs, model status, RBAC buttons, and details drawer', () => {
    const onOpenInc = vi.fn();
    const onOpenRca = vi.fn();
    render(
      <AnomalyTimelinePage
        items={[{ anomaly_id: 50, detected_at: '2026-12-26T10:00:00Z', service_name: 'booking-service', metric_or_event_key: 'http_latency_p95', observed_value: 2.1, baseline_value: 0.2, detector_name: 'ZSCORE', anomaly_score: 4.2, severity: 'CRITICAL', data_quality_status: 'VALID', incident_id: 62 }]}
        total={1}
        analytics={{ total: 56, critical: 23, high: 25, affected_services: 5, linked_to_incidents: 56, behavioral_count: 16, operational_count: 40, by_severity: { CRITICAL: 23 }, by_detector: { ZSCORE: 30 }, by_service: [{ service_name: 'booking-service', count: 18 }], by_metric: [{ metric: 'http_latency_p95', count: 12 }], signal_breakdown: [{ name: 'Operational', value: 40 }, { name: 'Behavioral', value: 16 }] }}
        timeline={{ service: 'booking-service', metric_key: 'http_latency_p95', unit: 's', source_available: true, points: [{ ts: '10:00', value: 2.1 }], markers: [] }}
        models={[{ service_name: 'api-gateway', status: 'READY', sample_count: 120, feature_order: ['cpu', 'heap'] }]}
        detStatus={{ scheduler: { running: false, cycles_completed: 2, cycles_failed: 0 } }}
        services={[{ service_id: 4, name: 'booking-service' }]}
        filters={{ severity: 'ALL', detector_name: 'ALL', signal_type: 'ALL', range: 'ALL', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        userRole="OPERATOR"
        selectedDetail={{
          anomaly: { anomaly_id: 50, service_name: 'booking-service', metric_or_event_key: 'http_latency_p95', detector_name: 'ZSCORE', detector_version: 'zscore-v1.1', observed_value: 2.1, baseline_value: 0.2, configured_threshold: null, anomaly_score: 4.2, severity: 'CRITICAL', data_quality_status: 'VALID', explanation: 'Latency exceeded baseline.' },
          deviation: 1.9,
          incident: { incident_id: 62, incident_key: 'INC-62' },
          logs: { source_available: true, entries: [] },
          traces: { source_available: true, items: [] },
        }}
        onOpenIncident={onOpenInc}
        onOpenRca={onOpenRca}
        onRunDetection={vi.fn()}
        onTrainModels={vi.fn()}
      />,
    );
    expect(screen.getByText('Run Detection')).toBeInTheDocument();
    expect(screen.queryByText('Train Models')).not.toBeInTheDocument(); // OPERATOR cannot train!
    expect(screen.getByText('READY')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Incident #62/i }));
    expect(onOpenInc).toHaveBeenCalledWith(62);
    fireEvent.click(screen.getByRole('button', { name: /Analyze Root Cause/i }));
    expect(onOpenRca).toHaveBeenCalledWith(62);
  });

  it('renders RcaDashboardPage KPIs, heuristic provenance, tied candidates, uncertainty, RBAC, and graph', () => {
    const onNav = vi.fn();
    const onRun = vi.fn();
    const onExport = vi.fn();
    const { rerender } = render(
      <RcaDashboardPage
        summary={{ total_analyses: 95, incidents_analyzed: 25, completed_analyses: 90, inconclusive_analyses: 5, avg_duration_ms: 1920, total_candidates: 3587, tied_candidates: 3286, available_evidence_count: 148 }}
        incidents={[{ incident_id: 65, incident_key: 'INC-65', title: 'High latency', service_name: 'booking-service', severity: 'CRITICAL', status: 'OPEN', started_at: '2026-12-26T10:30:00Z', anomaly_count: 2, evidence_count: 4, latest_analysis_status: 'COMPLETED' }]}
        incidentsTotal={1}
        services={[{ service_id: 4, name: 'booking-service' }]}
        filters={{ q: '', service_id: '', severity: 'ALL', status: 'ALL', limit: 15, offset: 0 }}
        onFiltersChange={vi.fn()}
        selectedIncidentId={65}
        onSelectIncident={vi.fn()}
        context={{
          incident: { incident_id: 65, incident_key: 'INC-65', title: 'High latency', service_name: 'booking-service', severity: 'CRITICAL', status: 'OPEN' },
          diagnosis_status: 'UNCERTAIN',
          analysis: { analysis_id: 'RCA-TEST1', iteration_no: 2, analysis_status: 'COMPLETED', ranking_version: 'ranker-v1.1', graph_version: 'graph-v1.0', timings_json: { total_ms: 1920 }, explanation_json: { claims: { OBSERVED_FACT: ['Observed high latency'], CORRELATION: [], HYPOTHESIS: ['Rank #1'] }, limitations: ['Scores are heuristic.'] }, created_by: 'op', created_at: '2026-12-26T10:34:00Z' },
          candidates: [
            { candidate_id: 1, cause_code: 'DB_POOL_EXHAUSTION:booking-service', cause_category: 'DB_POOL_EXHAUSTION', service_name: 'booking-service', rank_position: 1, raw_score: 1.8, probability: null, belief_provenance: 'HEURISTIC_SCORE', evidence_coverage: 0.5, causal_status: 'CORRELATED', is_tied: true, is_dependency_only: false, supporting_evidence_json: [{}], contradicting_evidence_json: [], missing_evidence_json: [{}], description: 'Pool pressure' },
          ],
          history: [
            { analysis_id: 'RCA-TEST1', iteration_no: 2, analysis_status: 'COMPLETED', ranking_version: 'ranker-v1.1', timings_json: { total_ms: 1920 }, created_by: 'op', created_at: '2026-12-26T10:34:00Z' },
          ],
          evidence_items: [{ evidence_id: 11, source_type: 'METRIC', stance: 'SUPPORTING', service_name: 'booking-service', metric_name: 'db_pool_utilization', summary_redacted: 'Pool high', observed_at: '2026-12-26T10:33:00Z' }],
          evidence_counts: { SUPPORTING: 1, CONTRADICTING: 0, MISSING: 0, NEUTRAL: 0 },
          diagnostic_summary: { session_id: 'DIAG-1', belief_provenance: 'HEURISTIC', initial_entropy_bits: 1.85, final_entropy_bits: 0.72, entropy_reduction_bits: 1.13, probes_executed: 2, total_cost: 2.0, stopping_reason: 'MAX_PROBES_REACHED', probes: [] },
          invariant_evaluations: [],
          recommendations: [],
          dependency_graph: { node_count: 9, edge_count: 18, cycles: [['catalog-service', 'booking-service']], nodes: [{ name: 'booking-service' }, { name: 'mysql-db' }], edges: [{ source: 'booking-service', target: 'mysql-db', relationship_kind: 'STATIC' }] },
          suspected_services: ['booking-service'],
          grafana_url: 'http://127.0.0.1:3000/d/cinebook-app-obs/cinebook-application-observability?var-service=booking-service',
        }}
        userRole="VIEWER"
        onNavigate={onNav}
        onRunAnalysis={onRun}
        onExportReport={onExport}
      />,
    );
    expect(screen.getByText('95')).toBeInTheDocument();
    expect(screen.getByText(/N\/A \(HEURISTIC_SCORE\)/i)).toBeInTheDocument();
    expect(screen.getByText(/1.8500 bits/i)).toBeInTheDocument();
    expect(screen.getByText(/0.7200 bits/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Run Analysis/i })).not.toBeInTheDocument(); // VIEWER hidden
    fireEvent.click(screen.getByRole('button', { name: /Open Diagnostics/i }));
    expect(onNav).toHaveBeenCalledWith('diagnostics', 65);
    fireEvent.click(screen.getByRole('button', { name: /Export JSON/i }));
    expect(onExport).toHaveBeenCalledWith('RCA-TEST1', 'json');

    rerender(
      <RcaDashboardPage
        summary={{ total_analyses: 95 }}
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
    fireEvent.click(screen.getByRole('button', { name: /Run Analysis/i }));
    expect(onRun).toHaveBeenCalledWith(65);
  });

  it('renders EvidenceExplorerPage KPIs, tabs, details drawer, recovery SIMULATION_ONLY badge, and trace correlation', () => {
    const onNav = vi.fn();
    const onSelectEv = vi.fn();
    const onTrace = vi.fn();
    render(
      <EvidenceExplorerPage
        items={[{ evidence_id: 145, observed_at: '2026-12-26T10:33:50Z', service_name: 'api-gateway', incident_id: 65, source_type: 'TRACE', external_system: 'TEMPO', summary_redacted: 'Slow span detected', metric_value: 1.2, unit: 's', stance: 'SUPPORTING', data_quality_status: 'VALID', is_available: true, trace_id: '7aa3a8c23859e68eb267e807a3633bda' }]}
        total={1}
        summary={{ total: 148, available_count: 147, unavailable_count: 1, metric_count: 67, log_count: 0, trace_count: 27, with_trace_id_count: 27, invariant_count: 16, probe_count: 38, supporting_count: 115, contradicting_count: 33, by_source_type: { METRIC: 67, TRACE: 27 }, by_stance: { SUPPORTING: 115, CONTRADICTING: 33 }, by_quality: { VALID: 147 }, by_service: [{ service_name: 'api-gateway', count: 60 }] }}
        timeline={[{ kind: 'EVIDENCE_TRACE', id: 'EVD-145', incident_id: 65, service_name: 'api-gateway', source: 'TEMPO', status: 'SUPPORTING', summary: 'Slow span', observed_at: '2026-12-26T10:33:50Z' }]}
        recovery={[{ verification_id: 9, incident_id: 65, execution_uid: 'EXE-9', scenario: 'SIMULATED_SUCCESS', execution_mode: 'SIMULATION_ONLY', verification_status: 'PASSED', summary: 'Simulated ok', verified_at: '2026-12-26T10:35:00Z' }]}
        services={[{ service_id: 1, name: 'api-gateway' }]}
        filters={{ q: '', incident_id: '', service_id: '', source_type: 'ALL', external_system: 'ALL', stance: 'ALL', data_quality_status: 'ALL', range: 'ALL', limit: 25, offset: 0 }}
        onFiltersChange={vi.fn()}
        selectedIncidentId={65}
        selectedDetail={{ evidence: { evidence_id: 145, source_type: 'TRACE', external_system: 'TEMPO', service_name: 'api-gateway', incident_id: 65, stance: 'SUPPORTING', summary_redacted: 'Slow span detected', trace_id: '7aa3a8c23859e68eb267e807a3633bda', observed_at: '2026-12-26T10:33:50Z', collected_at: '2026-12-26T10:33:51Z' }, availability_state: 'AVAILABLE', grafana_links: { dashboard_url: 'http://127.0.0.1:3000/d/cinebook-app-obs' } }}
        onSelectEvidence={onSelectEv}
        onCorrelateTrace={onTrace}
        onNavigate={onNav}
      />,
    );
    expect(screen.getByText('148')).toBeInTheDocument();
    expect(screen.getByText('EVD-145')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Details/i }));
    expect(onSelectEv).toHaveBeenCalledWith(145);
    fireEvent.click(screen.getByRole('button', { name: /Correlate Trace & Logs/i }));
    expect(onTrace).toHaveBeenCalledWith('7aa3a8c23859e68eb267e807a3633bda');
    fireEvent.click(screen.getByRole('button', { name: /Recovery Verification/i }));
    expect(screen.getByText(/strictly simulated verifications/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Unified Timeline/i }));
    expect(screen.getByText(/Unified Investigation Timeline/i)).toBeInTheDocument();
  });
});
