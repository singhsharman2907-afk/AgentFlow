import { render, screen } from '@testing-library/react';
import { Activity } from 'lucide-react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { MetricCard } from '../components/common/MetricCard';
import { StatusBadge } from '../components/common/StatusBadge';
import { LoginPage } from '../pages/LoginPage';

describe('AgentFlow UI components', () => {
  it('renders StatusBadge with normalized label', () => {
    render(<StatusBadge status="awaiting_approval" />);
    expect(screen.getByText(/awaiting approval/i)).toBeInTheDocument();
  });

  it('renders MetricCard title and value', () => {
    render(<MetricCard title="Total Executions" value={42} subtitle="All time" icon={Activity} />);
    expect(screen.getByText('Total Executions')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
  });

  it('renders LoginPage sign-in form', () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/Sign in to AgentFlow/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Sign In/i })).toBeInTheDocument();
  });
});
