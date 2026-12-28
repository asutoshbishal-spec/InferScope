import { useEffect, useState } from 'react';
import Analytics from './components/Analytics';
import AgentTraces from './components/AgentTraces';
import Dashboard from './components/Dashboard';
import Header from './components/Header';
import InferenceExplorer from './components/InferenceExplorer';
import Settings from './components/Settings';
import Sidebar, { type NavigationPage } from './components/Sidebar';
import StartPage from './components/StartPage';
import SystemTelemetry from './components/SystemTelemetry';
import { apiService } from './services/api';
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
    records: 'available',
  });
  const [sidebarOpen, setSidebarOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const checkHealth = async () => {
      try {
        const health = await apiService.getHealth();
        if (!cancelled) {
          setDashboardStatus((current) => ({
            ...current,
            api: 'connected',
            service: health.status,
            database: health.database,
          }));
        }
      } catch (error) {
        if (!cancelled) {
          console.error('Failed to check API health:', error);
          setDashboardStatus((current) => ({
            ...current,
            api: 'disconnected',
            service: 'unknown',
            database: 'unknown',
          }));
        }
      }
    };

    void checkHealth();

    return () => {
      cancelled = true;
    };
  }, []);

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
              ) : currentPage === 'inferences' ? (
                <InferenceExplorer />
              ) : currentPage === 'analytics' ? (
                <Analytics />
              ) : currentPage === 'settings' ? (
                <Settings />
              ) : currentPage === 'telemetry' ? (
                <SystemTelemetry />
              ) : currentPage === 'agents' ? (
                <AgentTraces />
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
