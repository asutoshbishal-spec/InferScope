import { Menu, RefreshCw, Radio } from 'lucide-react';

interface HeaderProps {
  title: string;
  onRefresh?: () => void;
  connectionStatus: 'connected' | 'disconnected' | 'loading';
  onMenuToggle?: () => void;
}

export default function Header({
  title,
  onRefresh,
  connectionStatus,
  onMenuToggle,
}: HeaderProps) {
  const statusLabel = {
    connected: 'BACKEND CONNECTED',
    disconnected: 'BACKEND DISCONNECTED',
    loading: 'CONNECTING TO BACKEND',
  }[connectionStatus];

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
          <span className={`connection-dot ${connectionStatus}`} />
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

        <Radio size={17} color="#38cce8" />
      </div>
    </header>
  );
}