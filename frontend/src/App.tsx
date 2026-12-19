import { useState } from 'react';
import Dashboard from './components/Dashboard';
import Header from './components/Header';
import Sidebar from './components/Sidebar';

type Page = 'dashboard' | 'inferences' | 'analytics' | 'settings' | 'telemetry' | 'agents';

const pageTitles: Record<Page, string> = {
  dashboard: 'Command Center',
  inferences: 'Inference Explorer',
  analytics: 'Analytics',
  settings: 'System Settings',
  telemetry: 'System Telemetry',
  agents: 'Agent Traces',
};

function App() {
  const [currentPage, setCurrentPage] = useState<Page>('dashboard');
  const [connectionStatus, setConnectionStatus] =
    useState<'connected' | 'disconnected' | 'loading'>('loading');
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const handleRefresh = () => {
    window.location.reload();
  };

  return (
    <div className="app-shell">
      <Sidebar
        currentPage={currentPage}
        onPageChange={(page) => setCurrentPage(page as Page)}
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen((current) => !current)}
      />

      <div
        className={`sidebar-backdrop ${sidebarOpen ? 'visible' : ''}`}
        onClick={() => setSidebarOpen(false)}
        aria-hidden="true"
      />

      <div className="app-main">
        <Header
          title={pageTitles[currentPage]}
          onRefresh={handleRefresh}
          connectionStatus={connectionStatus}
          onMenuToggle={() => setSidebarOpen((current) => !current)}
        />

        <main className="content-area">
          {currentPage === 'dashboard' ? (
            <Dashboard connectionStatus={connectionStatus} onConnectionStatusChange={setConnectionStatus} />
          ) : (
            <section className="page-placeholder">
              <div>
                <p className="eyebrow">MODULE IN DEVELOPMENT</p>
                <h1 className="page-heading">{pageTitles[currentPage]}</h1>
                <p className="page-description">
                  This module will be implemented in a future InferScope milestone.
                </p>
              </div>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}

export default App;