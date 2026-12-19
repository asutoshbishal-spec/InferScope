import { useState } from 'react';
import Dashboard from './components/Dashboard';
import Header from './components/Header';
import Sidebar, { type NavigationPage } from './components/Sidebar';
import StartPage from './components/StartPage';
import type { DashboardStatus } from './types';

const pageTitles: Record<NavigationPage, string> = {
  start: 'Welcome',
  dashboard: 'Command Center',
  inferences: 'Inference Explorer',
  analytics: 'Analytics',
  settings: 'System Settings',
  telemetry: 'System Telemetry',
  agents: 'Agent Traces',
};

function App() {
  const [currentPage, setCurrentPage] = useState<NavigationPage>('start');
  const [dashboardStatus, setDashboardStatus] = useState<DashboardStatus>({
    api: 'checking',
    service: 'unknown',
    database: 'unknown',
    records: 'loading',
  });
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const handleRefresh = () => {
    window.location.reload();
  };

  const handlePageChange = (page: NavigationPage) => {
    setCurrentPage(page);
    if (window.innerWidth <= 850) {
      setSidebarOpen(false);
    }
  };

  return (
    <div className="app-shell">
      {currentPage === 'start' ? (
        <StartPage onNavigate={handlePageChange} />
      ) : (
        <>
          <Sidebar
            currentPage={currentPage}
            onPageChange={handlePageChange}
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
              dashboardStatus={dashboardStatus}
              onMenuToggle={() => setSidebarOpen((current) => !current)}
            />

            <main className="content-area">
              {currentPage === 'dashboard' ? (
                <Dashboard
                  dashboardStatus={dashboardStatus}
                  onDashboardStatusChange={setDashboardStatus}
                />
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
        </>
      )}
    </div>
  );
}

export default App;