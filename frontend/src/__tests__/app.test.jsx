import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LoginPage } from '../pages/LoginPage';
import { OverviewPage } from '../pages/MonitoringPages';
import { InvariantsPage } from '../pages/DiagnosisPages';
import { ServiceHealthPage } from '../pages/ServiceHealthPage';
import { Badge } from '../components/Badge';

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
    expect(screen.getByText('58')).toBeInTheDocument();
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
        data={{ ...baseData, telemetryOverview: { source_available: { prometheus: true, loki: true, tempo: true, grafana: true }, recent_errors: [], series: {} } }}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByText(/No application errors detected in the selected time window/i)).toBeInTheDocument();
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
    expect(screen.getByText('Interactive Service Dependency Graph (1 edges)')).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText(/search service/i), { target: { value: 'gateway' } });
    expect(screen.getByText(/Monitored CineBook Components \(1 \/ 2\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /view details/i }));
    expect(onSelect).toHaveBeenCalledWith(1);
  });
});
