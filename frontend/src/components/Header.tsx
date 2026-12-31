import { Menu, RefreshCw, Radio } from 'lucide-react';
import type { DashboardStatus } from '../types';
import { getDashboardStatusPresentation } from '../utils/dashboardStatus';

interface HeaderProps {
  title: string;
  onRefresh?: () => void;
  dashboardStatus: DashboardStatus;
  onMenuToggle?: () => void;
}

export default function Header({
  title,
  onRefresh,
  dashboardStatus,
  onMenuToggle,
}: HeaderProps) {
  const { label: statusLabel, indicatorClass } =
    getDashboardStatusPresentation(dashboardStatus);

  return (
    <header className="app-header">
      <div className="header-left">
        <button
          type="button"
          className="header-action-button mobile-menu-button"
          onClick={onMenuToggle}
          aria-label="Open navigation"
        >
          <Menu size={18} />
        </button>

        <div>
          <h2 className="header-title">{title}</h2>
          <p className="header-subtitle">
            INFERENCE SYSTEM / LOCAL OBSERVABILITY NODE
          </p>
        </div>
      </div>

      <div className="header-actions">
        <div className="connection-indicator">
          <span className={`connection-dot ${indicatorClass}`} />
          <span>{statusLabel}</span>
        </div>

        <span className="header-divider" />

        <button
          type="button"
          className="header-action-button"
          onClick={onRefresh}
          title="Refresh application"
          aria-label="Refresh application"
        >
          <RefreshCw size={16} />
        </button>

        <Radio size={17} color="var(--cyan)" />
      </div>
    </header>
  );
}
