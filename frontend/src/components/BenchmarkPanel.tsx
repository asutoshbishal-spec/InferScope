import { useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, Gauge, Timer, Zap } from 'lucide-react';

import { apiService } from '../services/api';
import type { BenchmarkCreate, BenchmarkResults, BenchmarkRun } from '../types';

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

function metric(value: number | null, digits = 1): string | null {
  return value === null ? null : value.toFixed(digits);
}

export default function BenchmarkPanel() {
  const [form, setForm] = useState(initialForm);
  const [runs, setRuns] = useState<BenchmarkRun[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [results, setResults] = useState<{
    benchmarkId: number;
    data: BenchmarkResults;
  } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [refreshToken, setRefreshToken] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    const refresh = async () => {
      try {
        const history = await apiService.getBenchmarks({ limit: 50 });
        if (cancelled) return;
        setRuns(history);
        setSelectedId((current) => current ?? history[0]?.id ?? null);
        setError(null);
      } catch (loadError) {
        if (!cancelled) {
          console.error('Failed to load benchmark history:', loadError);
          setError('Benchmark history is unavailable. Check the backend connection.');
        }
      }
    };

    void refresh();
    const interval = window.setInterval(() => void refresh(), 1500);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [refreshToken]);

  useEffect(() => {
    let cancelled = false;

    if (selectedId === null) return;

    const refreshResults = async () => {
      try {
        const data = await apiService.getBenchmarkResults(selectedId);
        if (!cancelled) setResults({ benchmarkId: selectedId, data });
      } catch (loadError) {
        if (!cancelled) {
          console.error(`Failed to load results for benchmark ${selectedId}:`, loadError);
          setError(`Results for benchmark #${selectedId} are unavailable.`);
        }
      }
    };

    void refreshResults();
    const interval = window.setInterval(() => void refreshResults(), 1500);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, [selectedId, refreshToken]);

  const selectedRun = runs.find((run) => run.id === selectedId);
  const selectedResults =
    results?.benchmarkId === selectedId ? results.data : null;
  const completedRuns = useMemo(
    () => runs.filter((run) => run.status === 'completed'),
    [runs],
  );
  const throughputData = useMemo(
    () =>
      completedRuns
        .slice(0, 12)
        .reverse()
        .map((run) => ({
          name: `#${run.id}`,
          requestsPerSecond: run.requests_per_second,
          tokensPerSecond: run.tokens_per_second,
        })),
    [completedRuns],
  );

  const submitBenchmark = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await apiService.createBenchmark(form);
      setSelectedId(created.id);
      setRefreshToken((current) => current + 1);
    } catch (submitError) {
      console.error('Failed to start benchmark:', submitError);
      setError('Could not start the benchmark. Check the configuration and backend.');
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

  const statValues = [
    {
      label: 'REQUESTS / SEC',
      value: metric(selectedResults?.requests_per_second ?? null),
      unit: 'req/s',
      icon: Activity,
      color: '#58b4ff',
    },
    {
      label: 'TOKEN THROUGHPUT',
      value: metric(selectedResults?.tokens_per_second ?? null),
      unit: 'tok/s',
      icon: Zap,
      color: '#37d7ee',
    },
    {
      label: 'P95 LATENCY',
      value: metric(selectedResults?.p95_latency_ms ?? null),
      unit: 'ms',
      icon: Timer,
      color: '#b6a1ff',
    },
    {
      label: 'ERROR RATE',
      value:
        selectedResults &&
        selectedResults.successful_requests + selectedResults.failed_requests > 0
          ? (
              (selectedResults.failed_requests /
                (selectedResults.successful_requests + selectedResults.failed_requests)) *
              100
            ).toFixed(2)
          : null,
      unit: '%',
      icon: Gauge,
      color: '#f5bd59',
    },
  ];

  const errorRate =
    selectedResults &&
    selectedResults.successful_requests + selectedResults.failed_requests > 0
      ? (selectedResults.failed_requests /
          (selectedResults.successful_requests + selectedResults.failed_requests)) *
        100
      : null;

  return (
    <section className="dashboard-panel benchmark-panel">
      <div className="panel-header">
        <div>
          <h3 className="panel-heading">BENCHMARK ENGINE</h3>
          <p className="panel-subtitle">
            Run and inspect simulated or real-provider benchmark executions.
          </p>
        </div>
        <span className="simulation-label">
          {form.provider === 'simulated' ? 'SIMULATED PROVIDER' : 'REAL vLLM PROVIDER'}
        </span>
      </div>

      <div className="benchmark-content">
        {error && (
          <div className="error-message" role="alert">
            {error}
          </div>
        )}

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

        <div className="benchmark-history">
          <div className="benchmark-section-heading">
            <h4>Benchmark history</h4>
            <span>{runs.length} recorded</span>
          </div>
          {runs.length === 0 ? (
            <div className="table-empty">No benchmark runs recorded yet.</div>
          ) : (
            <div className="benchmark-run-list">
              {runs.map((run) => (
                <button
                  className={`benchmark-run ${run.id === selectedId ? 'selected' : ''}`}
                  key={run.id}
                  type="button"
                  onClick={() => setSelectedId(run.id)}
                >
                  <span>
                    <strong>{run.benchmark_name}</strong>
                    <small>
                      #{run.id} · {run.provider === 'vllm' ? 'REAL' : 'SIMULATED'} ·{' '}
                      {run.model_name} · {run.request_count} requests
                    </small>
                  </span>
                  <span className={`status-badge ${run.status}`}>{run.status}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="benchmark-detail">
          <div className="benchmark-section-heading">
            <h4>{selectedRun?.benchmark_name ?? 'Selected benchmark results'}</h4>
            <span>{selectedRun ? `#${selectedRun.id} · ${selectedRun.status}` : 'No run selected'}</span>
          </div>

          <div className="benchmark-stats">
            {statValues.map((stat) => {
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

          <div className="benchmark-error-rate">
            <div className="benchmark-section-heading">
              <h4>Error rate</h4>
              <span>{errorRate === null ? 'Unavailable' : `${errorRate.toFixed(2)}%`}</span>
            </div>
            <div
              className={`error-rate-track ${errorRate === null ? 'unavailable' : ''}`}
              aria-label={errorRate === null ? 'Error rate unavailable' : `Error rate ${errorRate.toFixed(2)} percent`}
            >
              {errorRate !== null && <span style={{ width: `${errorRate}%` }} />}
            </div>
          </div>

          <div className="benchmark-charts">
            <div>
              <h4>Measured throughput</h4>
              {throughputData.length === 0 ? (
                <p className="benchmark-unavailable">
                  Throughput is unavailable until a benchmark completes.
                </p>
              ) : (
                <div className="benchmark-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={throughputData}>
                      <CartesianGrid stroke="rgba(116,160,188,.13)" vertical={false} />
                      <XAxis dataKey="name" tick={{ fill: '#718da3', fontSize: 9 }} />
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
                      />
                      <Legend />
                      <Bar
                        yAxisId="requests"
                        dataKey="requestsPerSecond"
                        name="Requests / sec"
                        fill="#58b4ff"
                      />
                      <Bar
                        yAxisId="tokens"
                        dataKey="tokensPerSecond"
                        name="Tokens / sec"
                        fill="#31d8f2"
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
            <div>
              <h4>P50 / P95 / P99 latency (ms)</h4>
              {selectedResults?.p50_latency_ms === null ||
              selectedResults?.p95_latency_ms === null ||
              selectedResults?.p99_latency_ms === null ||
              !selectedResults ? (
                <p className="benchmark-unavailable">
                  Latency percentiles are unavailable for this run.
                </p>
              ) : (
                <div className="benchmark-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={[
                        { percentile: 'P50', latency: selectedResults.p50_latency_ms },
                        { percentile: 'P95', latency: selectedResults.p95_latency_ms },
                        { percentile: 'P99', latency: selectedResults.p99_latency_ms },
                      ]}
                    >
                      <CartesianGrid stroke="rgba(116,160,188,.13)" vertical={false} />
                      <XAxis dataKey="percentile" tick={{ fill: '#718da3', fontSize: 9 }} />
                      <YAxis tick={{ fill: '#718da3', fontSize: 9 }} unit=" ms" />
                      <Tooltip
                        contentStyle={{
                          background: '#0b1c2c',
                          border: '1px solid rgba(49,216,242,.25)',
                          borderRadius: 8,
                          color: '#e3f6ff',
                          fontSize: 11,
                        }}
                      />
                      <Bar dataKey="latency" name="Latency (ms)" fill="#a995ff" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {selectedResults?.error_message && (
            <div className="error-message" role="status">
              {selectedResults.error_message}
            </div>
          )}
          <p className="benchmark-result-note">
            {!selectedResults
              ? 'Benchmark measurements unavailable'
              : selectedResults.execution_type === 'SIMULATED'
                ? 'SIMULATED · measured against the local simulator'
                : 'REAL PROVIDER · measured against the configured provider'}
          </p>
        </div>
      </div>
    </section>
  );
}
