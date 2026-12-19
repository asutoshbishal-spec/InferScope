import NeuralBrainLogo from './NeuralBrainLogo';
import {
  Activity,
  BarChart3,
  BrainCircuit,

  Gauge,
  LayoutDashboard,
  Network,
  Settings,
  type LucideIcon,
} from 'lucide-react';

interface SidebarProps {
  currentPage: string;
  onPageChange: (page: string) => void;
  isOpen: boolean;
  onToggle: () => void;
}

const menuItems: Array<{
  id: string;
  label: string;
  icon: LucideIcon;
}> = [
  { id: 'dashboard', label: 'Command Center', icon: LayoutDashboard },
  { id: 'inferences', label: 'Inference Explorer', icon: Activity },
  { id: 'analytics', label: 'Analytics & Benchmarks', icon: BarChart3 },
  { id: 'telemetry', label: 'System Telemetry', icon: Gauge },
  { id: 'agents', label: 'Agent Traces', icon: Network },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({
  currentPage,
  onPageChange,
  isOpen,
  onToggle,
}: SidebarProps) {
  return (
    <aside className={`app-sidebar ${isOpen ? 'is-open' : ''}`}>
      <div className="brand-area">
        <div className="brand-mark">
          <NeuralBrainLogo />
        </div>
        <div>
          <h1 className="brand-name">INFERSCOPE</h1>
          <p className="brand-caption">AI inference observability</p>
        </div>
      </div>

      <div className="nav-section-label">Monitoring workspace</div>

      <nav className="nav-list" aria-label="Main navigation">
        {menuItems.map((item) => {
          const Icon = item.icon;
          const active = currentPage === item.id;

          return (
            <button
              key={item.id}
              type="button"
              className={`nav-link ${active ? 'active' : ''}`}
              aria-current={active ? 'page' : undefined}
              onClick={() => {
                onPageChange(item.id);
                if (window.innerWidth <= 850) {
                  onToggle();
                }
              }}
            >
              <Icon size={17} strokeWidth={1.8} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="nav-section-label">Environment</div>

      <div style={{ padding: '0 19px' }}>
        <div className="node-indicator">
          <span className="node-dot" />
          <span>Local monitoring node</span>
        </div>
      </div>

      <div className="sidebar-footer">
        <div className="node-indicator">
          <BrainCircuit size={14} color="#38cce8" />
          <span>InferScope Community</span>
        </div>
        <p className="sidebar-version">VERSION 0.1.0 · LOCAL INSTANCE</p>
      </div>
    </aside>
  );
}