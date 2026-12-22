import { useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Activity,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Clock,
  Filter,
  Loader2,
  RefreshCw,
  TrendingUp,
  Zap,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { apiService } from '../services/api';
import type { BenchmarkCreate, BenchmarkResults, BenchmarkRun } from '../types';
import { formatDate } from '../utils/formatters';

const initialForm: BenchmarkCreate = {
  benchmark_name: 'Local simulated benchmark',
  provider: 'simulated',
  model_name: 'simulated-model',
  execution_type: 'SIMULATED',
  server_url: null,
  request_count: 10,
  concurrency: 2,
  input_tokens: 128,
  output_tokens: 128,
  simulated_latency_ms: 50,
};

type FilterState = {
  provider: string;
  model: string;
  executionType: string;
  status: string;
};

function metric(value: number | null, digits = 1): string | null {
  if (value === null || value === undefined) return null;
  if (!Number.isFinite(value)) return null;
  return value.toFixed(digits);
}

export default function Analytics() {
  const [form, setForm] = useState(initialForm);
  const [runs, setRuns] = useState<BenchmarkRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [selectedRunResults, setSelectedRunResults] = useState<{
    benchmarkId: number;
    data: BenchmarkResults;
  } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [refreshToken, setRefreshToken] = useState(0);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [selectedResultError, setSelectedResultError] = useState<string | null>(null);
  const [comparisonError, setComparisonError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'execute' | 'history' | 'analytics' | 'compare'>('execute');
  
  // Filtering
  const [filters, setFilters] = useState<FilterState>({
    provider: '',
    model: '',
    executionType: '',
    status: '',
  });
  const [showFilters, setShowFilters] = useState(false);

  // Comparison
  const [compareIds, setCompareIds] = useState<[number | null, number | null]>([null, null]);
  const [compareResults, setCompareResults] = useState<{
    a: BenchmarkResults | null;
    b: BenchmarkResults | null;
  }>({ a: null, b: null });
  const [compareLoading, setCompareLoading] = useState(false);

  // Load benchmark history with conditional polling for running benchmarks
  useEffect(() => {
    let cancelled = false;
    let isPolling = false;

    const refresh = async () => {
      if (isPolling) return;
      isPolling = true;

      try {
        const history = await apiService.getBenchmarks({ limit: 50 });
        if (cancelled) return;
        setRuns(history);
        setSelectedRunId((current) => current ?? history[0]?.id ?? null);
        setHistoryError(null);
      } catch (loadError) {
        if (!cancelled) {
          console.error('Failed to load benchmark history:', loadError);
          setHistoryError('Benchmark history is unavailable. Check the backend connection.');
        }
      } finally {
        isPolling = false;
      }
    };

    // Initial fetch immediately on mount or when refreshToken changes
    void refresh();

    return () => {
      cancelled = true;
    };
  }, [refreshToken]);

  // Poll history only when benchmarks are running or queued
  useEffect(() => {
    const hasRunning = runs.some((r) => r.status === 'running' || r.status === 'queued');
    if (!hasRunning) return;

    let cancelled = false;
    let isPolling = false;

    const poll = async () => {
      if (isPolling) return;
      isPolling = true;

      try {
        const history = await apiService.getBenchmarks({ limit: 50 });
        if (cancelled) return;
        setRuns(history);
        setHistoryError(null);
      } catch (loadError) {
        if (!cancelled) {
          console.error('Failed to poll benchmark history:', loadError);
          setHistoryError('Benchmark history is unavailable. Check the backend connection.');
        }
      } finally {
        isPolling = false;
      }
    };

    const intervalId = window.setInterval(() => void poll(), 1500);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [runs]);

  // Load results for selected run
  useEffect(() => {
    let cancelled = false;
    let isPolling = false;

    const refreshResults = async () => {
      if (selectedRunId === null) {
        if (!cancelled) {
          setSelectedRunResults(null);
          setSelectedResultError(null);
        }
        return;
      }

      if (isPolling) return;
      isPolling = true;

      try {
        const data = await apiService.getBenchmarkResults(selectedRunId);
        if (!cancelled) {
          setSelectedRunResults({ benchmarkId: selectedRunId, data });
          setSelectedResultError(null);
        }
      } catch (loadError) {
        if (!cancelled) {
          console.error(`Failed to load results for benchmark ${selectedRunId}:`, loadError);
          setSelectedResultError(`Results for benchmark #${selectedRunId} are unavailable.`);
        }
      } finally {
        isPolling = false;
      }
    };

    // Initial fetch immediately when selection changes
    void refreshResults();

    return () => {
      cancelled = true;
    };
  }, [selectedRunId, refreshToken]);

  // Poll selected results only while the selected benchmark is queued or running
  useEffect(() => {
    if (selectedRunId === null) return;

    const selectedRun = runs.find((r) => r.id === selectedRunId);
    const isRunning = selectedRun?.status === 'running' || selectedRun?.status === 'queued';
    if (!isRunning) return;

    let cancelled = false;
    let isPolling = false;

    const pollResults = async () => {
      if (isPolling) return;
      isPolling = true;

      try {
        const data = await apiService.getBenchmarkResults(selectedRunId);
        if (!cancelled) {
          setSelectedRunResults({ benchmarkId: selectedRunId, data });
          setSelectedResultError(null);
        }
      } catch (loadError) {
        if (!cancelled) {
          console.error(`Failed to poll results for benchmark ${selectedRunId}:`, loadError);
          setSelectedResultError(`Results for benchmark #${selectedRunId} are unavailable.`);
        }
      } finally {
        isPolling = false;
      }
    };

    const intervalId = window.setInterval(() => void pollResults(), 1500);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [selectedRunId, runs]);

  // Load comparison results
  useEffect(() => {
    let cancelled = false;

    const loadComparison = async () => {
      if (compareIds[0] === null && compareIds[1] === null) {
        if (!cancelled) {
          setCompareResults({ a: null, b: null });
          setComparisonError(null);
          setCompareLoading(false);
        }
        return;
      }

      // Clear stale results before loading new data
      if (!cancelled) {
        setCompareResults({ a: null, b: null });
        setComparisonError(null);
      }

      setCompareLoading(true);

      try {
        const [a, b] = await Promise.all([
          compareIds[0] ? apiService.getBenchmarkResults(compareIds[0]) : Promise.resolve(null),
          compareIds[1] ? apiService.getBenchmarkResults(compareIds[1]) : Promise.resolve(null),
        ]);

        if (!cancelled) {
          setCompareResults({ a, b });
        }
      } catch (loadError) {
        if (!cancelled) {
          console.error('Failed to load comparison results:', loadError);
          setComparisonError('Failed to load comparison results. One or both benchmarks may be unavailable.');
        }
      } finally {
        if (!cancelled) {
          setCompareLoading(false);
        }
      }
    };

    void loadComparison();

    return () => {
      cancelled = true;
    };
  }, [compareIds]);

  const selectedRun = runs.find((run) => run.id === selectedRunId);
  const currentResults =
    selectedRunResults?.benchmarkId === selectedRunId ? selectedRunResults.data : null;

  // Filter runs
  const filteredRuns = useMemo(() => {
    return runs.filter((run) => {
      if (filters.provider && run.provider !== filters.provider) return false;
      if (filters.model && !run.model_name.toLowerCase().includes(filters.model.toLowerCase())) return false;
      if (filters.executionType && run.execution_type !== filters.executionType) return false;
      if (filters.status && run.status !== filters.status) return false;
      return true;
    });
  }, [runs, filters]);

  // Get unique values for filters
  const uniqueProviders = useMemo(() => [...new Set(runs.map((r) => r.provider))], [runs]);
  const uniqueExecutionTypes = useMemo(() => [...new Set(runs.map((r) => r.execution_type))], [runs]);
  const uniqueStatuses = useMemo(() => [...new Set(runs.map((r) => r.status))], [runs]);

  // Check if any benchmarks are running
  const hasRunningBenchmarks = runs.some((r) => r.status === 'running' || r.status === 'queued');

  const submitBenchmark = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmitting(true);
    setHistoryError(null);
    setSelectedResultError(null);
    setComparisonError(null);
    try {
      const created = await apiService.createBenchmark(form);
      setSelectedRunId(created.id);
      setRefreshToken((current) => current + 1);
    } catch (submitError) {
      console.error('Failed to start benchmark:', submitError);
      setHistoryError('Could not start the benchmark. Check the configuration and backend.');
    } finally {
      setSubmitting(false);
    }
  };

  const selectProvider = (provider: BenchmarkCreate['provider']) => {
    setForm((current) => {
      let modelName = current.model_name;
      if (provider === 'vllm' && modelName === 'simulated-model') modelName = '';
      if (provider === 'simulated' && modelName === '') modelName = 'simulated-model';
      return {
        ...current,
        provider,
        execution_type: provider === 'simulated' ? 'SIMULATED' : 'REAL',
        model_name: modelName,
        server_url:
          provider === 'simulated'
            ? null
            : current.server_url ?? 'http://127.0.0.1:8000/v1',
      };
    });
  };

  const updateNumber = (
    field: 'request_count' | 'concurrency' | 'input_tokens' | 'output_tokens' | 'simulated_latency_ms',
    value: string,
  ) => {
    setForm((current) => ({ ...current, [field]: Number(value) }));
  };

  const clearFilters = () => {
    setFilters({ provider: '', model: '', executionType: '', status: '' });
  };

  const handleCompareSelect = (index: 0 | 1, id: number | null) => {
    setCompareIds((current) => {
      const otherIndex = index === 0 ? 1 : 0;
      // Prevent selecting the same benchmark for both Run A and Run B
      if (id !== null && current[otherIndex] === id) {
        return current;
      }
      const newIds = [...current] as [number | null, number | null];
      newIds[index] = id;
      return newIds;
    });
  };

  // Historical analytics data
  const completedRuns = useMemo(() => {
    return filteredRuns
      .filter((run) => run.status === 'completed')
      .sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime());
  }, [filteredRuns]);

  const latestCompletedRuns = useMemo(() => {
    return completedRuns.slice(-20);
  }, [completedRuns]);

  const historicalThroughputData = useMemo(() => {
    return latestCompletedRuns.map((run) => {
      const date = new Date(run.created_at);
      return {
        name: `#${run.id}`,
        timestamp: new Date(run.created_at).toLocaleString(),
        compactTimestamp: date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }),
        fullTimestamp: run.created_at,
        provider: run.provider,
        executionType: run.execution_type,
        requestsPerSecond: Number.isFinite(run.requests_per_second) ? run.requests_per_second : null,
        tokensPerSecond: Number.isFinite(run.tokens_per_second) ? run.tokens_per_second : null,
      };
    });
  }, [latestCompletedRuns]);

  const historicalLatencyData = useMemo(() => {
    return latestCompletedRuns.map((run) => {
      const date = new Date(run.created_at);
      return {
        name: `#${run.id}`,
        timestamp: new Date(run.created_at).toLocaleString(),
        compactTimestamp: date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }),
        fullTimestamp: run.created_at,
        provider: run.provider,
        executionType: run.execution_type,
        p50: Number.isFinite(run.p50_latency_ms) ? run.p50_latency_ms : null,
        p95: Number.isFinite(run.p95_latency_ms) ? run.p95_latency_ms : null,
        p99: Number.isFinite(run.p99_latency_ms) ? run.p99_latency_ms : null,
      };
    });
  }, [latestCompletedRuns]);

  const historicalSuccessRateData = useMemo(() => {
    return latestCompletedRuns.map((run) => {
      const date = new Date(run.created_at);
      const total = run.successful_requests + run.failed_requests;
      const successRate = total > 0 ? (run.successful_requests / total) * 100 : null;
      return {
        name: `#${run.id}`,
        timestamp: new Date(run.created_at).toLocaleString(),
        compactTimestamp: date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }),
        fullTimestamp: run.created_at,
        provider: run.provider,
        executionType: run.execution_type,
        successRate,
        failedRequests: run.failed_requests,
      };
    });
  }, [latestCompletedRuns]);

  // Comparison calculations
  const calculateDifference = (a: number | null, b: number | null): { value: number | null; percent: number | null } => {
    if (a === null || a === undefined || !Number.isFinite(a)) return { value: null, percent: null };
    if (b === null || b === undefined || !Number.isFinite(b)) return { value: null, percent: null };
    if (b === 0) return { value: a - b, percent: null };
    const diff = a - b;
    const percent = (diff / b) * 100;
    return { value: diff, percent };
  };

  const runA = runs.find((r) => r.id === compareIds[0]);
  const runB = runs.find((r) => r.id === compareIds[1]);

  return (
    <div className="dashboard-stack">
      <div className="page-intro">
        <div>
          <p className="eyebrow">ANALYTICS & BENCHMARKS</p>
          <h1 className="page-heading">Performance Analytics</h1>
          <p className="page-description">
            Execute benchmarks, review historical performance data, and compare results across runs.
          </p>
        </div>
        {hasRunningBenchmarks && (
          <div className="simulation-label" style={{ borderColor: 'rgba(88, 180, 255, 0.24)', color: '#58b4ff' }}>
            <Loader2 size={14} className="animate-spin" />
            BENCHMARKS RUNNING
          </div>
        )}
      </div>

      {historyError && (
        <div className="error-message" role="alert">
          {historyError}
          <button
            type="button"
            onClick={() => setRefreshToken((c) => c + 1)}
            style={{ marginLeft: 12, background: 'none', border: 'none', color: '#31d8f2', cursor: 'pointer' }}
          >
            Retry
          </button>
        </div>
      )}

      {/* Tab Navigation */}
      <div className="tabs-nav">
        <button
          type="button"
          className={`tab-button ${activeTab === 'execute' ? 'active' : ''}`}
          onClick={() => setActiveTab('execute')}
        >
          <Zap size={16} />
          Execute Benchmark
        </button>
        <button
          type="button"
          className={`tab-button ${activeTab === 'history' ? 'active' : ''}`}
          onClick={() => setActiveTab('history')}
        >
          <Clock size={16} />
          History
        </button>
        <button
          type="button"
          className={`tab-button ${activeTab === 'analytics' ? 'active' : ''}`}
          onClick={() => setActiveTab('analytics')}
        >
          <BarChart3 size={16} />
          Analytics
        </button>
        <button
          type="button"
          className={`tab-button ${activeTab === 'compare' ? 'active' : ''}`}
          onClick={() => setActiveTab('compare')}
        >
          <TrendingUp size={16} />
          Compare
        </button>
      </div>

      {/* Execute Benchmark Tab */}
      {activeTab === 'execute' && (
        <section className="dashboard-panel benchmark-panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-heading">BENCHMARK EXECUTION</h3>
              <p className="panel-subtitle">
                Run simulated or real-provider benchmark executions.
              </p>
            </div>
            <span className="simulation-label">
              {form.provider === 'simulated' ? 'SIMULATED PROVIDER' : 'REAL vLLM PROVIDER'}
            </span>
          </div>

          <div className="benchmark-content">
            <form className="benchmark-form" onSubmit={submitBenchmark}>
              <label>
                Inference provider
                <select
                  value={form.provider}
                  onChange={(event) =>
                    selectProvider(event.target.value === 'vllm' ? 'vllm' : 'simulated')
                  }
                >
                  <option value="simulated">Simulated (local)</option>
                  <option value="vllm">vLLM-compatible server (real)</option>
                </select>
              </label>
              {form.provider === 'vllm' && (
                <label>
                  vLLM server URL
                  <input
                    type="url"
                    placeholder="http://127.0.0.1:8000/v1"
                    value={form.server_url ?? ''}
                    required
                    onChange={(event) =>
                      setForm((current) => ({ ...current, server_url: event.target.value }))
                    }
                  />
                </label>
              )}
              <label>
                Benchmark name
                <input
                  value={form.benchmark_name}
                  maxLength={100}
                  required
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      benchmark_name: event.target.value,
                    }))
                  }
                />
              </label>
              <label>
                Model name
                <input
                  value={form.model_name}
                  maxLength={255}
                  required
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      model_name: event.target.value,
                    }))
                  }
                />
              </label>
              <label>
                Requests
                <input
                  type="number"
                  min={1}
                  max={10000}
                  value={form.request_count}
                  onChange={(event) => updateNumber('request_count', event.target.value)}
                />
              </label>
              <label>
                Concurrency
                <input
                  type="number"
                  min={1}
                  max={64}
                  value={form.concurrency}
                  onChange={(event) => updateNumber('concurrency', event.target.value)}
                />
              </label>
              <label>
                Input tokens / request
                <input
                  type="number"
                  min={0}
                  max={1000000}
                  value={form.input_tokens}
                  onChange={(event) => updateNumber('input_tokens', event.target.value)}
                />
              </label>
              <label>
                Output tokens / request
                <input
                  type="number"
                  min={0}
                  max={1000000}
                  value={form.output_tokens}
                  onChange={(event) => updateNumber('output_tokens', event.target.value)}
                />
              </label>
              {form.provider === 'simulated' && (
                <label>
                  Simulated latency (ms)
                  <input
                    type="number"
                    min={0}
                    max={60000}
                    step="any"
                    value={form.simulated_latency_ms}
                    onChange={(event) =>
                      updateNumber('simulated_latency_ms', event.target.value)
                    }
                  />
                </label>
              )}
              <button className="benchmark-submit" type="submit" disabled={submitting}>
                {submitting
                  ? 'Starting…'
                  : `Start ${form.provider === 'simulated' ? 'simulated' : 'real vLLM'} benchmark`}
              </button>
            </form>

            <div className="benchmark-disclaimer">
              {form.provider === 'simulated'
                ? 'Simulated wall-clock measurements only; no model server is contacted.'
                : 'Real requests will be sent to the configured server. Optional bearer authentication is read from the backend VLLM_API_KEY environment variable.'}
            </div>
          </div>
        </section>
      )}

      {/* History Tab */}
      {activeTab === 'history' && (
        <section className="dashboard-panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-heading">BENCHMARK HISTORY</h3>
              <p className="panel-subtitle">
                View and inspect past benchmark executions.
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <button
                type="button"
                className="icon-button"
                onClick={() => setShowFilters(!showFilters)}
                title="Toggle filters"
              >
                <Filter size={16} />
              </button>
              <button
                type="button"
                className="icon-button"
                onClick={() => setRefreshToken((c) => c + 1)}
                title="Refresh"
              >
                <RefreshCw size={16} />
              </button>
            </div>
          </div>

          {showFilters && (
            <div className="filter-bar">
              <select
                value={filters.provider}
                onChange={(e) => setFilters({ ...filters, provider: e.target.value })}
              >
                <option value="">All providers</option>
                {uniqueProviders.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
              <input
                type="text"
                placeholder="Filter by model..."
                value={filters.model}
                onChange={(e) => setFilters({ ...filters, model: e.target.value })}
              />
              <select
                value={filters.executionType}
                onChange={(e) => setFilters({ ...filters, executionType: e.target.value })}
              >
                <option value="">All execution types</option>
                {uniqueExecutionTypes.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
              <select
                value={filters.status}
                onChange={(e) => setFilters({ ...filters, status: e.target.value })}
              >
                <option value="">All statuses</option>
                {uniqueStatuses.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
              <button
                type="button"
                onClick={clearFilters}
                className="secondary-button"
              >
                Clear filters
              </button>
            </div>
          )}

          {filteredRuns.length === 0 ? (
            <div className="table-empty">
              {runs.length === 0 ? 'No benchmark runs recorded yet.' : 'No benchmarks match the current filters.'}
            </div>
          ) : (
            <div className="benchmark-history-table">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Name</th>
                    <th>Provider</th>
                    <th>Model</th>
                    <th>Type</th>
                    <th>Status</th>
                    <th>Requests</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredRuns.map((run) => (
                    <tr
                      key={run.id}
                      className={selectedRunId === run.id ? 'selected' : ''}
                      onClick={() => setSelectedRunId(run.id)}
                      style={{ cursor: 'pointer' }}
                    >
                      <td>#{run.id}</td>
                      <td>{run.benchmark_name}</td>
                      <td>{run.provider}</td>
                      <td>{run.model_name}</td>
                      <td>{run.execution_type}</td>
                      <td>
                        <span className={`status-badge ${run.status}`}>{run.status}</span>
                      </td>
                      <td>{run.request_count}</td>
                      <td>{formatDate(run.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {selectedRun && (
            <div className="benchmark-detail" style={{ marginTop: 24 }}>
              <div className="benchmark-section-heading">
                <h4>{selectedRun.benchmark_name}</h4>
                <span>#{selectedRun.id} · {selectedRun.status}</span>
              </div>

              <div className="benchmark-stats">
                {[
                  { label: 'REQUESTS / SEC', value: metric(currentResults?.requests_per_second ?? null), unit: 'req/s', icon: Activity, color: '#58b4ff' },
                  { label: 'TOKEN THROUGHPUT', value: metric(currentResults?.tokens_per_second ?? null), unit: 'tok/s', icon: Zap, color: '#37d7ee' },
                  { label: 'P95 LATENCY', value: metric(currentResults?.p95_latency_ms ?? null), unit: 'ms', icon: Clock, color: '#b6a1ff' },
                  { label: 'SUCCESS RATE', value: currentResults && (currentResults.successful_requests + currentResults.failed_requests) > 0
                    ? ((currentResults.successful_requests / (currentResults.successful_requests + currentResults.failed_requests)) * 100).toFixed(2)
                    : null, unit: '%', icon: CheckCircle2, color: '#6de1b4' },
                ].map((stat) => {
                  const Icon = stat.icon;
                  return (
                    <div className="benchmark-stat" key={stat.label}>
                      <div className="benchmark-stat-top">
                        <span className="benchmark-stat-label">{stat.label}</span>
                        <Icon size={15} color={stat.color} />
                      </div>
                      <div className="benchmark-stat-value">
                        {stat.value ?? 'Unavailable'}
                        {stat.value !== null && (
                          <span className="benchmark-stat-unit">{stat.unit}</span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {selectedResultError && (
                <div className="error-message" role="alert">
                  {selectedResultError}
                </div>
              )}

              {currentResults?.error_message && (
                <div className="error-message" role="status">
                  {currentResults.error_message}
                </div>
              )}
              <p className="benchmark-result-note">
                {!currentResults
                  ? 'Benchmark measurements unavailable'
                  : currentResults.execution_type === 'SIMULATED'
                    ? 'SIMULATED · measured against the local simulator'
                    : 'REAL PROVIDER · measured against the configured provider'}
              </p>
            </div>
          )}
        </section>
      )}

      {/* Analytics Tab */}
      {activeTab === 'analytics' && (
        <section className="dashboard-panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-heading">HISTORICAL PERFORMANCE</h3>
              <p className="panel-subtitle">
                Performance trends based on the latest {latestCompletedRuns.length} completed benchmark runs (from {completedRuns.length} total completed runs).
              </p>
            </div>
          </div>

          {latestCompletedRuns.length === 0 ? (
            <div className="table-empty">
              No completed benchmarks available for analytics. Run some benchmarks first.
            </div>
          ) : (
            <div className="analytics-charts">
              <div className="chart-container">
                <h4>Throughput Over Time</h4>
                {historicalThroughputData.length === 0 ? (
                  <p className="benchmark-unavailable">No throughput data available.</p>
                ) : (
                  <div className="benchmark-chart">
                    <ResponsiveContainer width="100%" height={250}>
                      <LineChart data={historicalThroughputData}>
                        <CartesianGrid stroke="rgba(116,160,188,.13)" vertical={false} />
                        <XAxis
                          dataKey="fullTimestamp"
                          tick={{ fill: '#718da3', fontSize: 9 }}
                          tickFormatter={(value: string) => new Date(value).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        />
                        <YAxis yAxisId="requests" tick={{ fill: '#718da3', fontSize: 9 }} />
                        <YAxis
                          yAxisId="tokens"
                          orientation="right"
                          tick={{ fill: '#718da3', fontSize: 9 }}
                        />
                        <Tooltip
                          contentStyle={{
                            background: '#0b1c2c',
                            border: '1px solid rgba(49,216,242,.25)',
                            borderRadius: 8,
                            color: '#e3f6ff',
                            fontSize: 11,
                          }}
                          formatter={(value: number | null) => value === null || !Number.isFinite(value) ? 'N/A' : value.toFixed(1)}
                          labelFormatter={(label: string, payload: unknown) => {
                            const items = payload as Array<{ payload: { name: string; timestamp: string; provider: string; executionType: string } }> | undefined;
                            const item = items?.[0];
                            if (!item) return label;
                            return `#${item.payload.name?.replace('#', '')} · ${item.payload.timestamp} · ${item.payload.provider} · ${item.payload.executionType}`;
                          }}
                        />
                        <Legend />
                        <Line
                          yAxisId="requests"
                          dataKey="requestsPerSecond"
                          name="Requests / sec"
                          stroke="#58b4ff"
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          connectNulls={true}
                        />
                        <Line
                          yAxisId="tokens"
                          dataKey="tokensPerSecond"
                          name="Tokens / sec"
                          stroke="#31d8f2"
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          connectNulls={true}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="chart-container">
                <h4>Latency Percentiles Over Time</h4>
                {historicalLatencyData.length === 0 ? (
                  <p className="benchmark-unavailable">No latency data available.</p>
                ) : (
                  <div className="benchmark-chart">
                    <ResponsiveContainer width="100%" height={250}>
                      <LineChart data={historicalLatencyData}>
                        <CartesianGrid stroke="rgba(116,160,188,.13)" vertical={false} />
                        <XAxis
                          dataKey="fullTimestamp"
                          tick={{ fill: '#718da3', fontSize: 9 }}
                          tickFormatter={(value: string) => new Date(value).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        />
                        <YAxis tick={{ fill: '#718da3', fontSize: 9 }} unit=" ms" />
                        <Tooltip
                          contentStyle={{
                            background: '#0b1c2c',
                            border: '1px solid rgba(49,216,242,.25)',
                            borderRadius: 8,
                            color: '#e3f6ff',
                            fontSize: 11,
                          }}
                          formatter={(value: number | null) => value === null || !Number.isFinite(value) ? 'N/A' : `${value.toFixed(1)} ms`}
                          labelFormatter={(label: string, payload: unknown) => {
                            const items = payload as Array<{ payload: { name: string; timestamp: string; provider: string; executionType: string } }> | undefined;
                            const item = items?.[0];
                            if (!item) return label;
                            return `#${item.payload.name?.replace('#', '')} · ${item.payload.timestamp} · ${item.payload.provider} · ${item.payload.executionType}`;
                          }}
                        />
                        <Legend />
                        <Line dataKey="p50" name="P50" stroke="#6de1b4" strokeWidth={2} dot={{ r: 3 }} connectNulls={true} />
                        <Line dataKey="p95" name="P95" stroke="#b6a1ff" strokeWidth={2} dot={{ r: 3 }} connectNulls={true} />
                        <Line dataKey="p99" name="P99" stroke="#f5bd59" strokeWidth={2} dot={{ r: 3 }} connectNulls={true} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="chart-container">
                <h4>Success Rate Over Time</h4>
                {historicalSuccessRateData.length === 0 ? (
                  <p className="benchmark-unavailable">No success rate data available.</p>
                ) : (
                  <div className="benchmark-chart">
                    <ResponsiveContainer width="100%" height={250}>
                      <BarChart data={historicalSuccessRateData}>
                        <CartesianGrid stroke="rgba(116,160,188,.13)" vertical={false} />
                        <XAxis
                          dataKey="fullTimestamp"
                          tick={{ fill: '#718da3', fontSize: 9 }}
                          tickFormatter={(value: string) => new Date(value).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        />
                        <YAxis tick={{ fill: '#718da3', fontSize: 9 }} unit=" %" domain={[0, 100]} />
                        <Tooltip
                          contentStyle={{
                            background: '#0b1c2c',
                            border: '1px solid rgba(49,216,242,.25)',
                            borderRadius: 8,
                            color: '#e3f6ff',
                            fontSize: 11,
                          }}
                          formatter={(value: number | null) => value === null || !Number.isFinite(value) ? 'N/A' : `${value.toFixed(1)}%`}
                          labelFormatter={(label: string, payload: unknown) => {
                            const items = payload as Array<{ payload: { name: string; timestamp: string; provider: string; executionType: string } }> | undefined;
                            const item = items?.[0];
                            if (!item) return label;
                            return `#${item.payload.name?.replace('#', '')} · ${item.payload.timestamp} · ${item.payload.provider} · ${item.payload.executionType}`;
                          }}
                        />
                        <Bar dataKey="successRate" name="Success Rate" fill="#6de1b4" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="chart-container">
                <h4>Execution Duration</h4>
                {latestCompletedRuns.length === 0 ? (
                  <p className="benchmark-unavailable">No duration data available.</p>
                ) : (
                  <div className="benchmark-chart">
                    <ResponsiveContainer width="100%" height={250}>
                      <BarChart data={latestCompletedRuns.map((run) => {
                        const date = new Date(run.created_at);
                        return {
                          name: `#${run.id}`,
                          timestamp: new Date(run.created_at).toLocaleString(),
                          compactTimestamp: date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }),
                          fullTimestamp: run.created_at,
                          provider: run.provider,
                          executionType: run.execution_type,
                          duration: Number.isFinite(run.execution_duration_seconds) ? run.execution_duration_seconds : null,
                        };
                      })}>
                        <CartesianGrid stroke="rgba(116,160,188,.13)" vertical={false} />
                        <XAxis
                          dataKey="fullTimestamp"
                          tick={{ fill: '#718da3', fontSize: 9 }}
                          tickFormatter={(value: string) => new Date(value).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        />
                        <YAxis tick={{ fill: '#718da3', fontSize: 9 }} unit=" s" />
                        <Tooltip
                          contentStyle={{
                            background: '#0b1c2c',
                            border: '1px solid rgba(49,216,242,.25)',
                            borderRadius: 8,
                            color: '#e3f6ff',
                            fontSize: 11,
                          }}
                          formatter={(value: number | null) => value === null || !Number.isFinite(value) ? 'N/A' : `${value.toFixed(1)} s`}
                          labelFormatter={(label: string, payload: unknown) => {
                            const items = payload as Array<{ payload: { name: string; timestamp: string; provider: string; executionType: string } }> | undefined;
                            const item = items?.[0];
                            if (!item) return label;
                            return `#${item.payload.name?.replace('#', '')} · ${item.payload.timestamp} · ${item.payload.provider} · ${item.payload.executionType}`;
                          }}
                        />
                        <Bar dataKey="duration" name="Duration (s)" fill="#f5bd59" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            </div>
          )}
        </section>
      )}

      {/* Compare Tab */}
      {activeTab === 'compare' && (
        <section className="dashboard-panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-heading">BENCHMARK COMPARISON</h3>
              <p className="panel-subtitle">
                Compare performance metrics between two benchmark runs.
              </p>
            </div>
          </div>

          <div className="comparison-selectors">
            <div className="comparison-selector">
              <label>Run A</label>
              <select
                value={compareIds[0] ?? ''}
                onChange={(e) => handleCompareSelect(0, e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">Select benchmark...</option>
                {completedRuns.map((run) => (
                  <option key={run.id} value={run.id} disabled={compareIds[1] === run.id}>
                    #{run.id} - {run.benchmark_name} ({run.execution_type})
                  </option>
                ))}
              </select>
            </div>
            <ArrowRight size={20} color="#607f96" />
            <div className="comparison-selector">
              <label>Run B</label>
              <select
                value={compareIds[1] ?? ''}
                onChange={(e) => handleCompareSelect(1, e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">Select benchmark...</option>
                {completedRuns.map((run) => (
                  <option key={run.id} value={run.id} disabled={compareIds[0] === run.id}>
                    #{run.id} - {run.benchmark_name} ({run.execution_type})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {!compareIds[0] || !compareIds[1] ? (
            <div className="table-empty">
              Select two benchmark runs to compare their performance metrics.
            </div>
          ) : compareLoading ? (
            <div className="table-empty">
              <Loader2 size={16} className="animate-spin" style={{ display: 'inline-block', marginRight: 8 }} />
              Loading comparison data...
            </div>
          ) : comparisonError ? (
            <div className="error-message" role="alert">
              {comparisonError}
            </div>
          ) : (
            <div className="comparison-results">
              {runA && runB && (
                (runA.provider !== runB.provider ||
                 runA.execution_type !== runB.execution_type ||
                 runA.model_name !== runB.model_name ||
                 runA.request_count !== runB.request_count ||
                 runA.concurrency !== runB.concurrency ||
                 runA.input_tokens !== runB.input_tokens ||
                 runA.output_tokens !== runB.output_tokens) && (
                  <div className="error-message" style={{ marginBottom: 16, background: 'rgba(245, 189, 89, 0.1)', borderColor: '#f5bd59', color: '#f5bd59' }} role="alert">
                    <strong>Warning:</strong> These runs have different configurations and may not be directly comparable.
                    {runA.provider !== runB.provider && ` (Provider: ${runA.provider} vs ${runB.provider})`}
                    {runA.execution_type !== runB.execution_type && ` (Type: ${runA.execution_type} vs ${runB.execution_type})`}
                    {runA.model_name !== runB.model_name && ` (Model: ${runA.model_name} vs ${runB.model_name})`}
                  </div>
                )
              )}
              <div className="comparison-header">
                <div>
                  <strong>Run A</strong>
                  {runA && (
                    <small>
                      #{runA.id} · {runA.benchmark_name} · {runA.execution_type}
                    </small>
                  )}
                </div>
                <div>
                  <strong>Run B</strong>
                  {runB && (
                    <small>
                      #{runB.id} · {runB.benchmark_name} · {runB.execution_type}
                    </small>
                  )}
                </div>
              </div>

              <table className="comparison-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Run A</th>
                    <th>Run B</th>
                    <th>Difference (A - B)</th>
                    <th>% Change (A relative to B)</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    { label: 'Requests / Second', keyA: 'requests_per_second', unit: 'req/s', direction: 'higher' },
                    { label: 'Tokens / Second', keyA: 'tokens_per_second', unit: 'tok/s', direction: 'higher' },
                    { label: 'Input Tokens / Second', keyA: 'input_tokens_per_second', unit: 'tok/s', direction: 'higher' },
                    { label: 'Output Tokens / Second', keyA: 'output_tokens_per_second', unit: 'tok/s', direction: 'higher' },
                    { label: 'Average Latency', keyA: 'average_latency_ms', unit: 'ms', direction: 'lower' },
                    { label: 'P50 Latency', keyA: 'p50_latency_ms', unit: 'ms', direction: 'lower' },
                    { label: 'P95 Latency', keyA: 'p95_latency_ms', unit: 'ms', direction: 'lower' },
                    { label: 'P99 Latency', keyA: 'p99_latency_ms', unit: 'ms', direction: 'lower' },
                    { label: 'Time to First Token', keyA: 'time_to_first_token_ms', unit: 'ms', direction: 'lower' },
                    { label: 'Execution Duration', keyA: 'execution_duration_seconds', unit: 's', direction: 'lower' },
                    { label: 'Successful Requests', keyA: 'successful_requests', unit: '', direction: 'higher' },
                    { label: 'Failed Requests', keyA: 'failed_requests', unit: '', direction: 'lower' },
                  ].map((metricDef) => {
                    const valA = compareResults.a?.[metricDef.keyA as keyof BenchmarkResults] as number | null | undefined;
                    const valB = compareResults.b?.[metricDef.keyA as keyof BenchmarkResults] as number | null | undefined;
                    const diff = calculateDifference(valA ?? null, valB ?? null);

                    const getDiffColor = () => {
                      if (diff.value === null) return '';
                      if (metricDef.direction === 'higher') {
                        return diff.value > 0 ? 'diff-positive' : diff.value < 0 ? 'diff-negative' : '';
                      } else {
                        return diff.value < 0 ? 'diff-positive' : diff.value > 0 ? 'diff-negative' : '';
                      }
                    };

                    const getPercentColor = () => {
                      if (diff.percent === null) return '';
                      if (metricDef.direction === 'higher') {
                        return diff.percent > 0 ? 'diff-positive' : diff.percent < 0 ? 'diff-negative' : '';
                      } else {
                        return diff.percent < 0 ? 'diff-positive' : diff.percent > 0 ? 'diff-negative' : '';
                      }
                    };

                    return (
                      <tr key={metricDef.label}>
                        <td>{metricDef.label}</td>
                        <td>{valA === null || valA === undefined ? 'N/A' : `${metric(valA)}${metricDef.unit}`}</td>
                        <td>{valB === null || valB === undefined ? 'N/A' : `${metric(valB)}${metricDef.unit}`}</td>
                        <td>
                          {diff.value === null ? 'N/A' : (
                            <span className={getDiffColor()}>
                              {diff.value > 0 ? '+' : ''}{metric(diff.value)}{metricDef.unit}
                            </span>
                          )}
                        </td>
                        <td>
                          {diff.percent === null ? 'N/A' : (
                            <span className={getPercentColor()}>
                              {diff.percent > 0 ? '+' : ''}{diff.percent.toFixed(1)}%
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
