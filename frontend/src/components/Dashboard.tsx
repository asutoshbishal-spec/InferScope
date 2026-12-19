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
import type { InferenceRequest } from '../types';
import {
  calculateStats,
  formatLatency,
  formatNumber,
} from '../utils/formatters';

interface DashboardProps {
  connectionStatus: 'connected' | 'disconnected' | 'loading';
  onConnectionStatusChange: (
    status: 'connected' | 'disconnected' | 'loading',
  ) => void;
}

export default function Dashboard({
  onConnectionStatusChange,
  connectionStatus,
}: DashboardProps) {
  const [requests, setRequests] = useState<InferenceRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const handleDelete = async (id: number) => {
    try {
      await apiService.deleteInferenceRequest(id);
      setRequests((current) => current.filter((request) => request.id !== id));
    } catch (error) {
      console.error(`Failed to delete inference request ${id}:`, error);
      setLoadError(`Could not delete inference request #${id}.`);
    }
  };

  useEffect(() => {
    let cancelled = false;

    const loadData = async () => {
      try {
        await apiService.getHealth();

        const data = await apiService.getInferenceRequests({ limit: 100 });

        if (cancelled) {
          return;
        }

        setRequests(data);
        setLoadError(null);
        onConnectionStatusChange('connected');
      } catch (error) {
        if (cancelled) {
          return;
        }

        console.error('Failed to fetch InferScope data:', error);

        setLoadError(
          'Could not retrieve inference records. Check the backend connection and try again.',
        );

        onConnectionStatusChange('disconnected');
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
  }, [onConnectionStatusChange]);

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

  return (
    <div className="dashboard-stack">
      <div className="page-intro">
        <div>
          <p className="eyebrow">SYSTEM OVERVIEW / LOCAL NODE</p>
          <h1 className="page-heading">AI Inference Command Center</h1>
          <p className="page-description">
            Monitor inference activity, inspect model execution records, and
            observe benchmark telemetry.
          </p>
        </div>

        <div className="simulation-label" style={{ borderColor: 'rgba(53,214,154,.24)', color: '#6de1b4' }}>
          <span className="node-dot" />
          LOCAL INSTANCE
        </div>
      </div>

      <NeuralCore connectionStatus={connectionStatus} />

      {loadError && (
        <div className="error-message" role="alert">
          {loadError}
        </div>
      )}

      <section>
        <div className="section-heading">
          <h3 className="section-heading-title">Recorded inference metrics</h3>
          <span className="section-heading-note">
            Calculated from the latest {requests.length} records returned by the API
          </span>
        </div>

        <div className="metrics-grid">
          <StatCard
            title="Total requests"
            value={formatNumber(stats.totalRequests)}
            icon={Database}
            color="blue"
          />
          <StatCard
            title="Successful requests"
            value={formatNumber(stats.successfulRequests)}
            icon={CheckCircle2}
            color="green"
          />
          <StatCard
            title="Failed requests"
            value={formatNumber(stats.failedRequests)}
            icon={XCircle}
            color="red"
          />
          <StatCard
            title="Average latency"
            value={formatLatency(stats.averageLatency)}
            icon={Timer}
            color="purple"
          />
        </div>

        <div className="metrics-secondary" style={{ marginTop: 13 }}>
          <StatCard
            title="Input tokens"
            value={formatNumber(stats.totalInputTokens)}
            icon={Cpu}
            color="cyan"
          />
          <StatCard
            title="Output tokens"
            value={formatNumber(stats.totalOutputTokens)}
            icon={Zap}
            color="amber"
          />
        </div>
      </section>

      <BenchmarkPanel />

      <ActivityChart data={activityData} />

      <RecentInferencesTable
        requests={requests.slice(0, 10)}
        onDelete={handleDelete}
        loading={loading}
      />

      <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#607f96', fontSize: 9 }}>
        <Activity size={12} />
        {loading
          ? 'Synchronizing with backend...'
          : `Backend synchronization complete · ${requests.length} records loaded`}
      </div>
    </div>
  );
}