import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  Clock3,
  Loader2,
  RefreshCw,
  Server,
  XCircle,
} from 'lucide-react';
import {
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
import type {
  TelemetryMeasurement,
  TelemetryMeasurementName,
  TelemetryOverviewResponse,
  TelemetryRange,
  TelemetryStatusResponse,
} from '../types';

type LoadState = 'loading' | 'success' | 'error';
type StatusTone = 'healthy' | 'warning' | 'danger' | 'unknown' | 'loading';
type StatusResult =
  | { refreshVersion: number; state: 'success'; data: TelemetryStatusResponse }
  | { refreshVersion: number; state: 'error' };
type OverviewResult =
  | {
      range: TelemetryRange;
      refreshVersion: number;
      state: 'success';
      data: TelemetryOverviewResponse;
    }
  | { range: TelemetryRange; refreshVersion: number; state: 'error' };

interface ChartPoint {
  timestamp: number;
  [seriesKey: string]: number | undefined;
}

interface ChartSeries {
  key: string;
  label: string;
  color: string;
}

const rangeOptions: Array<{ value: TelemetryRange; label: string }> = [
  { value: '15m', label: '15 minutes' },
  { value: '1h', label: '1 hour' },
  { value: '6h', label: '6 hours' },
  { value: '24h', label: '24 hours' },
  { value: '7d', label: '7 days' },
];

const measurementTitles: Record<TelemetryMeasurementName, string> = {
  http_request_rate: 'HTTP request rate',
  http_status_breakdown: 'HTTP status breakdown',
  http_error_rate: 'HTTP error rate',
  inference_recorded_event_rate: 'Recorded inference event rate',
  inference_recorded_breakdown: 'Recorded inference breakdown',
  recorded_input_token_rate: 'Recorded input token rate',
  recorded_output_token_rate: 'Recorded output token rate',
  recorded_inference_latency_p50: 'Recorded latency p50',
  recorded_inference_latency_p95: 'Recorded latency p95',
  recorded_inference_latency_p99: 'Recorded latency p99',
  benchmark_execution_rate: 'Benchmark execution rate',
  benchmark_execution_count: 'Benchmark rolling-window execution count',
  benchmark_processed_request_rate: 'Processed request rate',
  benchmark_failed_request_rate: 'Failed request rate',
  benchmark_request_latency_p50: 'Benchmark request latency p50',
  benchmark_request_latency_p95: 'Benchmark request latency p95',
  benchmark_request_latency_p99: 'Benchmark request latency p99',
  benchmark_input_tokens_per_second: 'Benchmark input token throughput',
  benchmark_output_tokens_per_second: 'Benchmark output token throughput',
};

const chartColors = [
  '#39d4ef',
  '#61a8ff',
  '#55dfa6',
  '#f2bd62',
  '#bf9aff',
  '#ff7e98',
  '#77d9cc',
  '#e2e875',
];

function displayState(value: string): string {
  return value
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

function stateTone(value: string): StatusTone {
  if (['connected', 'ready', 'healthy'].includes(value)) return 'healthy';
  if (['not_configured', 'missing'].includes(value)) return 'warning';
  if (['unavailable', 'not_ready', 'unhealthy', 'disconnected'].includes(value)) {
    return 'danger';
  }
  return 'unknown';
}

function statusIcon(tone: StatusTone) {
  if (tone === 'healthy') return <CheckCircle2 size={17} aria-hidden="true" />;
  if (tone === 'warning') return <AlertTriangle size={17} aria-hidden="true" />;
  if (tone === 'danger') return <XCircle size={17} aria-hidden="true" />;
  if (tone === 'loading') return <Loader2 className="spinner" size={17} aria-hidden="true" />;
  return <CircleHelp size={17} aria-hidden="true" />;
}

function formatStatusTimestamp(value: string | null): string {
  if (!value) return 'Not reported';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Not reported' : date.toLocaleString();
}

function formatAxisTimestamp(timestamp: number, range: TelemetryRange): string {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat(undefined, {
    ...(range === '7d' ? { month: 'short', day: 'numeric' } : {}),
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date);
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);
}

function formatTooltipValue(value: unknown, unit: string): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return String(value ?? '');
  return `${formatNumber(value)} ${unit}`;
}

function describeLabels(labels: Record<string, string>): string {
  const entries = Object.entries(labels).sort(([left], [right]) => left.localeCompare(right));
  if (entries.length === 0) return '';
  return entries.map(([key, value]) => `${displayState(key)}: ${value}`).join(', ');
}

function hasSamples(measurement: TelemetryMeasurement): boolean {
  return measurement.series?.some((series) => series.samples?.length > 0) ?? false;
}

function StatusCard({
  title,
  value,
  tone,
  details,
}: {
  title: string;
  value: string;
  tone: StatusTone;
  details?: ReactNode;
}) {
  return (
    <article className={`telemetry-status-card tone-${tone}`}>
      <div className="telemetry-status-card-top">
        <p className="telemetry-status-label">{title}</p>
        <span className="telemetry-status-icon">{statusIcon(tone)}</span>
      </div>
      <p className="telemetry-status-value" role="status">{value}</p>
      {details && <div className="telemetry-status-details">{details}</div>}
    </article>
  );
}

function MeasurementPanel({
  title,
  measurements,
  unit,
  range,
}: {
  title: string;
  measurements: Array<TelemetryMeasurement | undefined>;
  unit: string;
  range: TelemetryRange;
}) {
  const chart = useMemo(() => {
    const rows = new Map<number, ChartPoint>();
    const series: ChartSeries[] = [];

    measurements.forEach((measurement) => {
      if (!measurement) return;
      if (measurement.status !== 'success') return;
      (measurement.series ?? []).forEach((item) => {
        const validSamples = (item.samples ?? []).filter((sample) =>
          Number.isFinite(new Date(sample.timestamp).getTime()) &&
          Number.isFinite(sample.value),
        );
        if (validSamples.length === 0) return;

        const key = `series_${series.length}`;
        const labels = describeLabels(item.labels ?? {});
        const metricName = measurementTitles[measurement.name];
        series.push({
          key,
          label: labels ? `${metricName} · ${labels}` : metricName,
          color: chartColors[series.length % chartColors.length],
        });

        validSamples.forEach((sample) => {
          const timestamp = new Date(sample.timestamp).getTime();
          const point = rows.get(timestamp) ?? { timestamp };
          point[key] = sample.value;
          rows.set(timestamp, point);
        });
      });
    });

    return {
      data: [...rows.values()].sort((left, right) => left.timestamp - right.timestamp),
      series,
    };
  }, [measurements]);

  const presentMeasurements = measurements.filter(
    (measurement): measurement is TelemetryMeasurement => measurement !== undefined,
  );
  const descriptions = [
    ...new Set(presentMeasurements.map((measurement) => measurement.description)),
  ];
  const hasChart = chart.data.length > 0 && chart.series.length > 0;

  return (
    <article className="dashboard-panel telemetry-chart-panel">
      <header className="panel-header">
        <div>
          <h3 className="panel-heading">{title}</h3>
          {descriptions.map((description) => (
            <p className="panel-subtitle" key={description}>{description}</p>
          ))}
        </div>
        <span className="telemetry-chart-unit">{unit}</span>
      </header>
      {measurements.map((measurement, index) => {
        if (!measurement) {
          return (
            <div
              className="telemetry-measurement-message message-warning"
              key={`missing_measurement_${index}`}
            >
              <span>The telemetry API did not return this measurement.</span>
            </div>
          );
        }
        const available = measurement.status === 'success' && hasSamples(measurement);
        if (available) return null;

        let message: string;
        let tone: 'empty' | 'warning' | 'error' = 'empty';
        if (measurement.status === 'query_failed') {
          message = measurement.error || 'The Prometheus query failed.';
          tone = 'error';
        } else if (measurement.status === 'unavailable') {
          message = measurement.error
            ? `This measurement is currently unavailable. ${measurement.error}`
            : 'This measurement is currently unavailable.';
          tone = 'warning';
        } else {
          message = 'No samples were returned for this measurement in the selected range.';
        }

        return (
          <div className={`telemetry-measurement-message message-${tone}`} key={measurement.name}>
            <span className="telemetry-measurement-name">{measurementTitles[measurement.name]}</span>
            <span>{message}</span>
          </div>
        );
      })}
      {hasChart && (
        <div className="telemetry-chart" role="img" aria-label={`${title} over time`}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chart.data} margin={{ top: 8, right: 14, bottom: 2, left: 2 }}>
              <CartesianGrid stroke="rgba(125, 166, 192, 0.12)" strokeDasharray="3 5" />
              <XAxis
                dataKey="timestamp"
                type="number"
                domain={['dataMin', 'dataMax']}
                tickFormatter={(value: number) => formatAxisTimestamp(value, range)}
                tick={{ fill: '#7997ad', fontSize: 9 }}
                axisLine={{ stroke: 'rgba(125, 166, 192, 0.18)' }}
                tickLine={false}
                minTickGap={28}
              />
              <YAxis
                tickFormatter={(value: number) => formatNumber(value)}
                tick={{ fill: '#7997ad', fontSize: 9 }}
                axisLine={false}
                tickLine={false}
                width={58}
                domain={['auto', 'auto']}
              />
              <Tooltip
                labelFormatter={(label) =>
                  typeof label === 'number'
                    ? new Date(label).toLocaleString()
                    : String(label)
                }
                formatter={(value) => formatTooltipValue(value, unit)}
                contentStyle={{
                  background: '#0b1928',
                  border: '1px solid rgba(92, 153, 190, 0.35)',
                  borderRadius: 8,
                  color: '#e4f3ff',
                  fontSize: 10,
                }}
                labelStyle={{ color: '#91abc1', marginBottom: 5 }}
              />
              {chart.series.length > 1 && <Legend wrapperStyle={{ fontSize: 9 }} />}
              {chart.series.map((series) => (
                <Line
                  key={series.key}
                  type="monotone"
                  dataKey={series.key}
                  name={series.label}
                  stroke={series.color}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 3 }}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  );
}

function getMeasurement(
  overview: TelemetryOverviewResponse,
  name: TelemetryMeasurementName,
): TelemetryMeasurement | undefined {
  return overview.measurements.find((item) => item.name === name);
}

export default function SystemTelemetry() {
  const [range, setRange] = useState<TelemetryRange>('1h');
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [statusResult, setStatusResult] = useState<StatusResult | null>(null);
  const [overviewResult, setOverviewResult] = useState<OverviewResult | null>(null);

  const currentStatusResult =
    statusResult?.refreshVersion === refreshVersion ? statusResult : null;
  const currentOverviewResult =
    overviewResult?.range === range && overviewResult.refreshVersion === refreshVersion
      ? overviewResult
      : null;
  const status = currentStatusResult?.state === 'success' ? currentStatusResult.data : null;
  const statusLoadState: LoadState = currentStatusResult
    ? currentStatusResult.state
    : 'loading';
  const overview = currentOverviewResult?.state === 'success'
    ? currentOverviewResult.data
    : null;
  const overviewLoadState: LoadState = currentOverviewResult
    ? currentOverviewResult.state
    : 'loading';

  useEffect(() => {
    let cancelled = false;

    void apiService.getTelemetryStatus().then(
      (response) => {
        if (cancelled) return;
        setStatusResult({ refreshVersion, state: 'success', data: response });
      },
      (error: unknown) => {
        if (cancelled) return;
        console.error('Failed to load telemetry status:', error);
        setStatusResult({ refreshVersion, state: 'error' });
      },
    );

    return () => {
      cancelled = true;
    };
  }, [refreshVersion]);

  useEffect(() => {
    let cancelled = false;

    void apiService.getTelemetryOverview(range).then(
      (response) => {
        if (cancelled) return;
        setOverviewResult({ range, refreshVersion, state: 'success', data: response });
      },
      (error: unknown) => {
        if (cancelled) return;
        console.error('Failed to load telemetry overview:', error);
        setOverviewResult({ range, refreshVersion, state: 'error' });
      },
    );

    return () => {
      cancelled = true;
    };
  }, [range, refreshVersion]);

  const refresh = () => setRefreshVersion((current) => current + 1);
  const canShowOverview = overviewLoadState === 'success' && overview !== null;

  return (
    <div className="dashboard-stack telemetry-page">
      <div className="page-intro telemetry-page-intro">
        <div>
          <p className="eyebrow">PROMETHEUS / APPLICATION HEALTH</p>
          <h1 className="page-heading">System Telemetry</h1>
          <p className="page-description">
            Prometheus-backed application, recorded inference, and benchmark telemetry.
          </p>
        </div>
        <div className="telemetry-controls">
          <label className="telemetry-range-control">
            <span>Time range</span>
            <select
              value={range}
              onChange={(event) => setRange(event.target.value as TelemetryRange)}
              aria-label="Telemetry time range"
            >
              {rangeOptions.map((option) => (
                <option value={option.value} key={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="telemetry-refresh-button"
            onClick={refresh}
            disabled={statusLoadState === 'loading' || overviewLoadState === 'loading'}
            aria-label="Refresh telemetry status and measurements"
          >
            {statusLoadState === 'loading' || overviewLoadState === 'loading' ? (
              <Loader2 className="spinner" size={15} aria-hidden="true" />
            ) : (
              <RefreshCw size={15} aria-hidden="true" />
            )}
            Refresh
          </button>
        </div>
      </div>

      <section className="telemetry-section" aria-labelledby="telemetry-status-heading">
        <div className="telemetry-section-heading">
          <div>
            <p className="eyebrow">MONITORING STATUS</p>
            <h2 id="telemetry-status-heading">Prometheus connection and scrape health</h2>
          </div>
          <Server size={18} aria-hidden="true" />
        </div>

        {statusLoadState === 'error' && (
          <div className="telemetry-api-error" role="alert">
            <XCircle size={18} aria-hidden="true" />
            <span>Prometheus status could not be loaded. Check the backend connection and retry.</span>
            <button type="button" onClick={refresh}>Retry</button>
          </div>
        )}

        <div className="telemetry-status-grid">
          {statusLoadState === 'loading' && (
            <>
              <StatusCard title="Prometheus connectivity" value="Loading status" tone="loading" />
              <StatusCard title="Prometheus readiness" value="Loading status" tone="loading" />
              <StatusCard title="InferScope scrape target" value="Loading status" tone="loading" />
            </>
          )}
          {status && statusLoadState === 'success' && (
            <>
              <StatusCard
                title="Prometheus connectivity"
                value={displayState(status.connectivity)}
                tone={stateTone(status.connectivity)}
              />
              <StatusCard
                title="Prometheus readiness"
                value={displayState(status.readiness)}
                tone={stateTone(status.readiness)}
              />
              <StatusCard
                title="InferScope scrape target"
                value={displayState(status.target.state)}
                tone={stateTone(status.target.state)}
                details={
                  <>
                    <span>{status.target.target_count} active target{status.target.target_count === 1 ? '' : 's'}</span>
                    <span><Clock3 size={12} aria-hidden="true" /> Last scrape: {formatStatusTimestamp(status.target.last_scrape_at)}</span>
                    <span><CheckCircle2 size={12} aria-hidden="true" /> Last successful scrape: {formatStatusTimestamp(status.target.last_successful_scrape_at)}</span>
                    {status.target.scrape_error && (
                      <span className="telemetry-scrape-error">
                        Scrape detail: {status.target.scrape_error}
                      </span>
                    )}
                  </>
                }
              />
            </>
          )}
          {statusLoadState === 'error' && (
            <>
              <StatusCard title="Prometheus connectivity" value="Unavailable" tone="danger" />
              <StatusCard title="Prometheus readiness" value="Unavailable" tone="danger" />
              <StatusCard title="InferScope scrape target" value="Unavailable" tone="danger" />
            </>
          )}
        </div>
        <p className="telemetry-status-note">
          Current target health and the last successful scrape are reported separately.
        </p>
      </section>

      <section className="telemetry-section" aria-labelledby="telemetry-measurements-heading">
        <div className="telemetry-section-heading">
          <div>
            <p className="eyebrow">MEASUREMENTS</p>
            <h2 id="telemetry-measurements-heading">Application and workload metrics</h2>
          </div>
          {canShowOverview && (
            <p className="telemetry-window-meta">
              {formatStatusTimestamp(overview.start)} – {formatStatusTimestamp(overview.end)}
              <span>Query step {overview.step_seconds}s</span>
            </p>
          )}
        </div>

        {overviewLoadState === 'loading' && (
          <div className="telemetry-overview-loading" role="status">
            <Loader2 className="spinner" size={19} aria-hidden="true" />
            <span>Loading measurements for {rangeOptions.find((item) => item.value === range)?.label}…</span>
          </div>
        )}
        {overviewLoadState === 'error' && (
          <div className="telemetry-api-error" role="alert">
            <XCircle size={18} aria-hidden="true" />
            <span>Telemetry measurements could not be loaded. Check the backend connection and retry.</span>
            <button type="button" onClick={refresh}>Retry</button>
          </div>
        )}

        {canShowOverview && (
          <>
            <div className="telemetry-metric-group">
              <h3><Activity size={15} aria-hidden="true" /> HTTP metrics</h3>
              <div className="telemetry-chart-grid">
                <MeasurementPanel title="Request rate" measurements={[getMeasurement(overview, 'http_request_rate')]} unit="requests/s" range={range} />
                <MeasurementPanel title="HTTP status-code breakdown" measurements={[getMeasurement(overview, 'http_status_breakdown')]} unit="requests/s" range={range} />
                <MeasurementPanel title="HTTP error rate" measurements={[getMeasurement(overview, 'http_error_rate')]} unit="requests/s" range={range} />
              </div>
            </div>

            <div className="telemetry-metric-group">
              <h3><Activity size={15} aria-hidden="true" /> Inference activity</h3>
              <p className="telemetry-group-note">
                These are recorded inference events and metadata, not a live model-serving activity feed.
              </p>
              <div className="telemetry-chart-grid">
                <MeasurementPanel title="Recorded inference event rate" measurements={[getMeasurement(overview, 'inference_recorded_event_rate')]} unit="events/s" range={range} />
                <MeasurementPanel title="Recorded inference breakdown" measurements={[getMeasurement(overview, 'inference_recorded_breakdown')]} unit="events/s" range={range} />
              </div>
            </div>

            <div className="telemetry-metric-group">
              <h3><Activity size={15} aria-hidden="true" /> Token rates</h3>
              <p className="telemetry-group-note">
                Input and output rates reflect recorded inference data, not necessarily live provider throughput.
              </p>
              <div className="telemetry-chart-grid">
                <MeasurementPanel
                  title="Recorded input and output token rates"
                  measurements={[
                    getMeasurement(overview, 'recorded_input_token_rate'),
                    getMeasurement(overview, 'recorded_output_token_rate'),
                  ]}
                  unit="tokens/s"
                  range={range}
                />
              </div>
            </div>

            <div className="telemetry-metric-group">
              <h3><Clock3 size={15} aria-hidden="true" /> Recorded inference latency</h3>
              <div className="telemetry-chart-grid">
                <MeasurementPanel
                  title="Recorded latency percentiles"
                  measurements={[
                    getMeasurement(overview, 'recorded_inference_latency_p50'),
                    getMeasurement(overview, 'recorded_inference_latency_p95'),
                    getMeasurement(overview, 'recorded_inference_latency_p99'),
                  ]}
                  unit="seconds"
                  range={range}
                />
              </div>
            </div>

            <div className="telemetry-metric-group">
              <h3><Activity size={15} aria-hidden="true" /> Benchmark metrics</h3>
              <div className="telemetry-chart-grid">
                <MeasurementPanel title="Benchmark execution activity" measurements={[getMeasurement(overview, 'benchmark_execution_rate')]} unit="executions/s" range={range} />
                <MeasurementPanel
                  title="Executions within the rolling rate window"
                  measurements={[getMeasurement(overview, 'benchmark_execution_count')]}
                  unit="executions / rate window"
                  range={range}
                />
                <MeasurementPanel
                  title="Processed and failed request rates"
                  measurements={[
                    getMeasurement(overview, 'benchmark_processed_request_rate'),
                    getMeasurement(overview, 'benchmark_failed_request_rate'),
                  ]}
                  unit="requests/s"
                  range={range}
                />
                <MeasurementPanel
                  title="Benchmark request latency percentiles"
                  measurements={[
                    getMeasurement(overview, 'benchmark_request_latency_p50'),
                    getMeasurement(overview, 'benchmark_request_latency_p95'),
                    getMeasurement(overview, 'benchmark_request_latency_p99'),
                  ]}
                  unit="seconds"
                  range={range}
                />
                <MeasurementPanel
                  title="Benchmark token throughput"
                  measurements={[
                    getMeasurement(overview, 'benchmark_input_tokens_per_second'),
                    getMeasurement(overview, 'benchmark_output_tokens_per_second'),
                  ]}
                  unit="tokens/s"
                  range={range}
                />
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
