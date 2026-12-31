import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Cpu,
  Database,
  Timer,
  XCircle,
  Zap,
} from 'lucide-react';

import ActivityChart from './ActivityChart';
import BenchmarkPanel from './BenchmarkPanel';
import NeuralCore from './NeuralCore';
import RecentInferencesTable from './RecentInferencesTable';
import StatCard from './StatCard';

import { apiService } from '../services/api';
import type { DashboardStatus, InferenceRequest } from '../types';
import {
  calculateStats,
  formatLatency,
  formatNumber,
} from '../utils/formatters';

interface DashboardProps {
  dashboardStatus: DashboardStatus;
  onDashboardStatusChange: (status: DashboardStatus) => void;
}

export default function Dashboard({
  dashboardStatus,
  onDashboardStatusChange,
}: DashboardProps) {
  const [requests, setRequests] = useState<InferenceRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [hasLoadedData, setHasLoadedData] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const handleDelete = async (id: number) => {
    try {
      await apiService.deleteInferenceRequest(id);
      setRequests((current) => current.filter((request) => request.id !== id));
      setActionError(null);
    } catch (error) {
      console.error(`Failed to delete inference request ${id}:`, error);
      setActionError(`Could not delete inference request #${id}.`);
    }
  };

  useEffect(() => {
    let cancelled = false;

    const loadData = async () => {
      onDashboardStatusChange({
        api: 'checking',
        service: 'unknown',
        database: 'unknown',
        records: 'loading',
      });

      try {
        let health;
        try {
          health = await apiService.getHealth();
        } catch (error) {
          if (cancelled) {
            return;
          }

          console.error('Failed to check InferScope health:', error);
          setLoadError(
            'Could not connect to the backend. Inference records are unavailable.',
          );
          onDashboardStatusChange({
            api: 'disconnected',
            service: 'unknown',
            database: 'unknown',
            records: 'unavailable',
          });
          return;
        }

        if (cancelled) {
          return;
        }

        onDashboardStatusChange({
          api: 'connected',
          service: health.status,
          database: health.database,
          records: 'loading',
        });

        if (health.database === 'unhealthy') {
          setLoadError(
            'The backend is reachable, but the database is unavailable. Inference records could not be loaded.',
          );
          onDashboardStatusChange({
            api: 'connected',
            service: health.status,
            database: health.database,
            records: 'unavailable',
          });
          return;
        }

        let data;
        try {
          data = await apiService.getInferenceRequests({ limit: 100 });
        } catch (error) {
          if (cancelled) {
            return;
          }

          console.error('Failed to fetch InferScope data:', error);
          setLoadError(
            'The backend and database are reachable, but inference records could not be retrieved.',
          );
          onDashboardStatusChange({
            api: 'connected',
            service: health.status,
            database: health.database,
            records: 'unavailable',
          });
          return;
        }

        if (cancelled) {
          return;
        }

        setRequests(data);
        setHasLoadedData(true);
        setLoadError(null);
        onDashboardStatusChange({
          api: 'connected',
          service: health.status,
          database: health.database,
          records: 'available',
        });
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    void loadData();

    return () => {
      cancelled = true;
    };
  }, [onDashboardStatusChange]);

  const stats = useMemo(() => calculateStats(requests), [requests]);

  const activityData = useMemo(
    () =>
      [...requests]
        .sort(
          (a, b) =>
            new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
        )
        .slice(-20)
        .map((request) => ({
          time: new Date(request.created_at).toLocaleTimeString([], {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
          }),
          requests: 1,
        })),
    [requests],
  );
  const metricValue = (value: number) =>
    loading ? '...' : hasLoadedData ? formatNumber(value) : '—';
  const latencyValue = loading
    ? '...'
    : hasLoadedData
      ? formatLatency(stats.averageLatency)
      : '—';

  return (
    <div className="dashboard-stack">
      <div className="page-intro">
        <div>
          <p className="eyebrow">SYSTEM OVERVIEW / LOCAL NODE</p>
          <h1 className="page-heading">AI Inference Command Center</h1>
          <p className="page-description">
            Review recorded inference activity, inspect model execution records,
            and observe benchmark telemetry.
          </p>
        </div>

        <div className="simulation-label" style={{ borderColor: 'var(--border)', color: 'var(--green)' }}>
          <span className="node-dot" />
          LOCAL INSTANCE
        </div>
      </div>

      <NeuralCore dashboardStatus={dashboardStatus} />

      {loadError && (
        <div className="error-message" role="alert">
          {loadError}
        </div>
      )}
      {actionError && (
        <div className="error-message" role="alert">
          {actionError}
        </div>
      )}

      <section>
        <div className="section-heading">
          <h3 className="section-heading-title">Recorded inference metrics</h3>
          <span className="section-heading-note">
            Calculated from up to 100 latest API records currently loaded
          </span>
        </div>

        <div className="metrics-grid">
          <StatCard
            title="Total requests"
            value={metricValue(stats.totalRequests)}
            icon={Database}
            color="blue"
          />
          <StatCard
            title="Successful requests"
            value={metricValue(stats.successfulRequests)}
            icon={CheckCircle2}
            color="green"
          />
          <StatCard
            title="Failed requests"
            value={metricValue(stats.failedRequests)}
            icon={XCircle}
            color="red"
          />
          <StatCard
            title="Average latency"
            value={latencyValue}
            icon={Timer}
            color="purple"
          />
        </div>

        <div className="metrics-secondary" style={{ marginTop: 13 }}>
          <StatCard
            title="Input tokens"
            value={metricValue(stats.totalInputTokens)}
            icon={Cpu}
            color="cyan"
          />
          <StatCard
            title="Output tokens"
            value={metricValue(stats.totalOutputTokens)}
            icon={Zap}
            color="amber"
          />
        </div>
      </section>

      <BenchmarkPanel />

      <ActivityChart data={activityData} loading={loading} error={loadError} />

      <RecentInferencesTable
        requests={requests.slice(0, 10)}
        onDelete={handleDelete}
        loading={loading}
        error={loadError}
      />

      <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'var(--text-secondary)', fontSize: 9 }}>
        <Activity size={12} />
        {loading
          ? 'Checking API and database; loading up to 100 records...'
          : loadError
            ? 'Inference record synchronization failed · metrics unavailable'
            : `Loaded ${requests.length} of up to 100 inference records`}
      </div>
    </div>
  );
}
