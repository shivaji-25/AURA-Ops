import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { LoginPage } from '../pages/LoginPage';
import { OverviewPage } from '../pages/MonitoringPages';
import { Badge } from '../components/Badge';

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
        data={{ services, incidents: [], anomalies: [], invariantsSummary: {}, approvals: [] }}
        onRefresh={vi.fn()}
        onNavigate={vi.fn()}
      />,
    );
    expect(screen.getByText('1 / 3')).toBeInTheDocument();
    expect(screen.getByText(/2 UNKNOWN \(no exporter\)/i)).toBeInTheDocument();
    expect(screen.getAllByText('UNKNOWN').length).toBeGreaterThanOrEqual(2);
  });
});
