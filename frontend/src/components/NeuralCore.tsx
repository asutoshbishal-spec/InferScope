import { Activity, BrainCircuit, ShieldCheck } from 'lucide-react';
import NeuralBrainLogo from './NeuralBrainLogo';

interface NeuralCoreProps {
  connectionStatus: 'connected' | 'disconnected' | 'loading';
}

export default function NeuralCore({ connectionStatus }: NeuralCoreProps) {
  const online = connectionStatus === 'connected';

  return (
    <section className="neural-panel">
      <div className="neural-visual">
        <div className="neural-ring" />

        <div className="neural-brain-stage">
          <div className="neural-orbit orbit-one" />
          <div className="neural-orbit orbit-two" />
          <div className="neural-brain-glow" />

          <NeuralBrainLogo size={235} variant="hero" />
        </div>
      </div>

      <div className="neural-core-copy">
        <div className="core-status">
          <span className={`connection-dot ${connectionStatus}`} />
          {online
            ? 'BACKEND CONNECTION ACTIVE'
            : connectionStatus === 'loading'
              ? 'CONNECTING TO BACKEND'
              : 'BACKEND OFFLINE'}
        </div>

        <p className="eyebrow" style={{ marginTop: 20 }}>
          INFERENCE INTELLIGENCE
        </p>

        <h2 className="core-title">NEURAL CORE</h2>

        <p className="core-description">
          Centralized visibility into model inference, neural signal activity,
          execution performance, and system telemetry.
        </p>

        <div className="core-meta">
          <div className="core-meta-item">
            <span className="core-meta-label">OBSERVABILITY</span>
            <span className="core-meta-value">
              <Activity size={12} style={{ display: 'inline', marginRight: 5 }} />
              {online ? 'Connected' : 'Pending'}
            </span>
          </div>

          <div className="core-meta-item">
            <span className="core-meta-label">DATA INTEGRITY</span>
            <span className="core-meta-value">
              <ShieldCheck size={12} style={{ display: 'inline', marginRight: 5 }} />
              API sourced
            </span>
          </div>
        </div>

        <p style={{ margin: '15px 0 0', color: '#607f96', fontSize: 9 }}>
          <BrainCircuit size={12} style={{ display: 'inline', marginRight: 5 }} />
          ANIMATED NEURAL CIRCUIT VISUALIZATION
        </p>
      </div>
    </section>
  );
}