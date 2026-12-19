import { Activity, ArrowDown, ArrowRight, Cpu, Zap } from 'lucide-react';
import NeuralBrainLogo from './NeuralBrainLogo';

interface StartPageProps {
  onNavigate: (page: 'dashboard') => void;
}

const capabilities = [
  {
    icon: Activity,
    title: 'Monitor',
    description: 'Review recorded inference requests and backend/database health.',
  },
  {
    icon: Cpu,
    title: 'Benchmark',
    description: 'Compare throughput, latency, and model performance.',
  },
  {
    icon: Zap,
    title: 'Diagnose',
    description: 'Find bottlenecks with clear, actionable signals.',
  },
];

export default function StartPage({ onNavigate }: StartPageProps) {
  return (
    <main className="start-page">
      <header className="landing-header">
        <NeuralBrainLogo variant="wordmark" size={34} />
        <span className="landing-header-note">
          <span className="landing-status-dot" />
          INFERENCE OBSERVABILITY
        </span>
      </header>

      <section className="landing-hero" aria-labelledby="landing-title">
        <div className="landing-copy">
          <p className="landing-eyebrow">
            <span className="landing-eyebrow-line" />
            AI INFERENCE INFRASTRUCTURE
          </p>
          <h1 id="landing-title">Intelligence Behind Every Inference</h1>
          <p className="landing-tagline">Monitor. Benchmark. Diagnose. Optimize.</p>
          <p className="landing-description">
            Your comprehensive platform for LLM inference performance,
            observability and intelligent diagnostics.
          </p>

          <div className="landing-actions">
            <button
              type="button"
              className="landing-primary"
              onClick={() => onNavigate('dashboard')}
            >
              Open Command Center
              <ArrowRight size={17} aria-hidden="true" />
            </button>
            <a className="landing-secondary" href="#capabilities">
              Explore Capabilities
              <ArrowDown size={16} aria-hidden="true" />
            </a>
          </div>

          <div className="landing-proof">
            <span className="landing-proof-mark" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            Built for production inference. Designed for clarity.
          </div>
        </div>

        <div className="landing-visual" aria-hidden="true">
          <div className="landing-visual-grid" />
          <div className="landing-glow landing-glow--cyan" />
          <div className="landing-glow landing-glow--blue" />
          <div className="landing-orbit landing-orbit--outer" />
          <div className="landing-orbit landing-orbit--inner" />
          <span className="landing-particle landing-particle--one" />
          <span className="landing-particle landing-particle--two" />
          <span className="landing-particle landing-particle--three" />
          <span className="landing-particle landing-particle--four" />
          <span className="landing-particle landing-particle--five" />
          <div className="landing-emblem">
            <NeuralBrainLogo
              variant="hero"
              size={360}
              className="landing-emblem-logo"
            />
          </div>
          <div className="landing-energy-beam" />
          <div className="landing-platform">
            <div className="landing-platform-top">
              <div className="landing-chip">
                <span>IS</span>
              </div>
              <span className="landing-chip-label">INFERENCE CORE</span>
              <span className="landing-chip-indicator" />
            </div>
            <div className="landing-platform-base" />
          </div>
          <div className="landing-visual-caption">
            <span className="landing-caption-rule" />
            NEURAL CIRCUIT / VISUALIZATION
          </div>
        </div>
      </section>

      <section
        className="landing-capabilities"
        id="capabilities"
        aria-label="Platform capabilities"
      >
        {capabilities.map(({ icon: Icon, title, description }, index) => (
          <article className="landing-capability" key={title}>
            <span className="landing-capability-index">0{index + 1}</span>
            <span className="landing-capability-icon">
              <Icon size={18} strokeWidth={1.7} aria-hidden="true" />
            </span>
            <div>
              <h2>{title}</h2>
              <p>{description}</p>
            </div>
          </article>
        ))}
      </section>
    </main>
  );
}
