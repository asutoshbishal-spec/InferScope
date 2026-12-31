import { Activity, BrainCircuit, Database } from 'lucide-react';
import NeuralBrainLogo from './NeuralBrainLogo';
import type { DashboardStatus } from '../types';
import { getDashboardStatusPresentation } from '../utils/dashboardStatus';

interface NeuralCoreProps {
  dashboardStatus: DashboardStatus;
}

export default function NeuralCore({ dashboardStatus }: NeuralCoreProps) {
  const { label, indicatorClass } =
    getDashboardStatusPresentation(dashboardStatus);

  return (
    <section className="neural-panel">
      <div className="neural-visual">
        <div className="neural-ring" />

        <div className="neural-brain-stage">
          <div className="neural-orbit orbit-one" />
          <div className="neural-orbit orbit-two" />
          <div className="neural-brain-glow" />

          <NeuralBrainLogo
            size={235}
            variant={dashboardStatus.api === 'checking' ? 'loading' : 'hero'}
          />
        </div>
      </div>

      <div className="neural-core-copy">
        <div className={`core-status ${indicatorClass}`}>
          <span className={`connection-dot ${indicatorClass}`} />
          {label}
        </div>

        <p className="eyebrow" style={{ marginTop: 20 }}>
          INFERENCE INTELLIGENCE
        </p>

        <h2 className="core-title">NEURAL CORE</h2>

        <p className="core-description">
          Review recorded inference requests, inspect execution data, and check
          backend and database health.
        </p>

        <div className="core-meta">
          <div className="core-meta-item">
            <span className="core-meta-label">API STATUS</span>
            <span className="core-meta-value">
              <Activity size={12} style={{ display: 'inline', marginRight: 5 }} />
              {dashboardStatus.api === 'connected'
                ? 'Reachable'
                : dashboardStatus.api === 'checking'
                  ? 'Checking'
                  : 'Unavailable'}
            </span>
          </div>

          <div className="core-meta-item">
            <span className="core-meta-label">DATABASE STATUS</span>
            <span className="core-meta-value">
              <Database size={12} style={{ display: 'inline', marginRight: 5 }} />
              {dashboardStatus.database === 'unknown'
                ? 'Unknown'
                : dashboardStatus.database === 'healthy'
                  ? 'Healthy'
                  : 'Unavailable'}
            </span>
          </div>
        </div>

        <p style={{ margin: '15px 0 0', color: 'var(--text-secondary)', fontSize: 9 }}>
          <BrainCircuit size={12} style={{ display: 'inline', marginRight: 5 }} />
          ANIMATED NEURAL CIRCUIT VISUALIZATION
        </p>
      </div>
    </section>
  );
}
