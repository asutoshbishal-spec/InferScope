export type InferenceStatus = 'queued' | 'running' | 'completed' | 'failed';

export interface InferenceRequest {
  id: number;
  provider: string;
  model_name: string;
  status: InferenceStatus;
  input_tokens: number;
  output_tokens: number;
  time_to_first_token_ms: number | null;
  total_latency_ms: number | null;
  created_at: string;
}

export interface InferenceRequestCreate {
  provider: string;
  model_name: string;
  status: InferenceStatus;
  input_tokens?: number;
  output_tokens?: number;
  time_to_first_token_ms?: number | null;
  total_latency_ms?: number | null;
}

// Backend validation constraints for reference:
// provider: 1-100 characters
// model_name: 1-255 characters
// input_tokens: >= 0
// output_tokens: >= 0
// time_to_first_token_ms: >= 0 or null
// total_latency_ms: >= 0 or null

export interface HealthStatus {
  status: 'healthy' | 'degraded';
  service: string; // Backend returns "InferScope API"
  database: 'healthy' | 'unhealthy';
}

export interface DashboardStatus {
  api: 'checking' | 'connected' | 'disconnected';
  service: 'unknown' | 'healthy' | 'degraded';
  database: 'unknown' | 'healthy' | 'unhealthy';
  records: 'loading' | 'available' | 'unavailable';
}

export interface InferenceListParams {
  limit?: number;
  offset?: number;
  provider?: string;
  model_name?: string;
  status?: string;
}

export type BenchmarkStatus = 'queued' | 'running' | 'completed' | 'failed';

export interface BenchmarkCreate {
  benchmark_name: string;
  provider: 'simulated' | 'vllm';
  model_name: string;
  execution_type: 'SIMULATED' | 'REAL';
  server_url: string | null;
  request_count: number;
  concurrency: number;
  input_tokens: number;
  output_tokens: number;
  simulated_latency_ms: number;
}

export interface BenchmarkRun {
  id: number;
  benchmark_name: string;
  provider: string;
  model_name: string;
  execution_type: string;
  server_url: string | null;
  status: BenchmarkStatus;
  request_count: number;
  concurrency: number;
  input_tokens: number;
  output_tokens: number;
  simulated_latency_ms: number;
  successful_requests: number;
  failed_requests: number;
  average_latency_ms: number | null;
  minimum_latency_ms: number | null;
  maximum_latency_ms: number | null;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
  p99_latency_ms: number | null;
  requests_per_second: number | null;
  input_tokens_per_second: number | null;
  output_tokens_per_second: number | null;
  tokens_per_second: number | null;
  time_to_first_token_ms: number | null;
  execution_duration_seconds: number | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  error_message: string | null;
}

export type BenchmarkResults = Pick<
  BenchmarkRun,
  | 'id'
  | 'status'
  | 'execution_type'
  | 'request_count'
  | 'successful_requests'
  | 'failed_requests'
  | 'average_latency_ms'
  | 'minimum_latency_ms'
  | 'maximum_latency_ms'
  | 'p50_latency_ms'
  | 'p95_latency_ms'
  | 'p99_latency_ms'
  | 'requests_per_second'
  | 'input_tokens_per_second'
  | 'output_tokens_per_second'
  | 'tokens_per_second'
  | 'time_to_first_token_ms'
  | 'execution_duration_seconds'
  | 'error_message'
>;

export interface DashboardStats {
  totalRequests: number;
  successfulRequests: number;
  failedRequests: number;
  averageLatency: number | null;
  totalInputTokens: number;
  totalOutputTokens: number;
}

export interface SettingsData {
  app_name: string;
  app_version: string;
  app_description: string;
  environment: string;
  supported_providers: string[];
  vllm_request_timeout_seconds: number;
  vllm_api_key_configured: boolean;
  prometheus_client_available: boolean;
  metrics_endpoint: string;
}


export type TelemetryRange = '15m' | '1h' | '6h' | '24h' | '7d';

export type TelemetryConnectivity =
  | 'connected'
  | 'unavailable'
  | 'not_configured';

export type TelemetryReadiness =
  | 'ready'
  | 'not_ready'
  | 'unavailable'
  | 'not_configured';

export type TelemetryTargetHealth =
  | 'healthy'
  | 'unhealthy'
  | 'missing'
  | 'unavailable'
  | 'not_configured';

export type TelemetryMeasurementStatus =
  | 'success'
  | 'no_samples'
  | 'query_failed'
  | 'unavailable';

export type TelemetryCategory =
  | 'http'
  | 'inference'
  | 'tokens'
  | 'latency'
  | 'benchmarks';

export type TelemetryMeasurementName =
  | 'http_request_rate'
  | 'http_status_breakdown'
  | 'http_error_rate'
  | 'inference_recorded_event_rate'
  | 'inference_recorded_breakdown'
  | 'recorded_input_token_rate'
  | 'recorded_output_token_rate'
  | 'recorded_inference_latency_p50'
  | 'recorded_inference_latency_p95'
  | 'recorded_inference_latency_p99'
  | 'benchmark_execution_rate'
  | 'benchmark_execution_count'
  | 'benchmark_processed_request_rate'
  | 'benchmark_failed_request_rate'
  | 'benchmark_request_latency_p50'
  | 'benchmark_request_latency_p95'
  | 'benchmark_request_latency_p99'
  | 'benchmark_input_tokens_per_second'
  | 'benchmark_output_tokens_per_second';

export interface InferScopeTargetStatus {
  job: 'inferscope';
  state: TelemetryTargetHealth;
  target_count: number;
  last_scrape_at: string | null;
  last_successful_scrape_at: string | null;
  scrape_error: string | null;
}

export interface TelemetryStatusResponse {
  connectivity: TelemetryConnectivity;
  readiness: TelemetryReadiness;
  target: InferScopeTargetStatus;
}

export interface TelemetrySample {
  timestamp: string;
  value: number;
}

export interface TelemetrySeries {
  labels: Record<string, string>;
  samples: TelemetrySample[];
}

export interface TelemetryMeasurement {
  name: TelemetryMeasurementName;
  category: TelemetryCategory;
  description: string;
  status: TelemetryMeasurementStatus;
  series: TelemetrySeries[];
  error: string | null;
}

export interface TelemetryOverviewResponse {
  range: TelemetryRange;
  start: string;
  end: string;
  step_seconds: number;
  measurements: TelemetryMeasurement[];
}

export type TraceStatus = 'UNSET' | 'OK' | 'ERROR';
export type TraceSpanStatus =
  | 'STATUS_CODE_UNSET'
  | 'STATUS_CODE_OK'
  | 'STATUS_CODE_ERROR';

export interface TraceSummary {
  trace_id: string;
  service_name: string | null;
  operation_name: string | null;
  status: TraceStatus | null;
  start_time: string | null;
  end_time: string | null;
  duration_ms: number | null;
  span_count: number;
  error_count: number;
}

export interface TraceListParams {
  limit?: number;
  offset?: number;
  search?: string;
  service_name?: string;
  status?: TraceStatus;
  operation_name?: string;
  min_duration_ms?: number;
  max_duration_ms?: number;
  start_time_from?: string;
  start_time_to?: string;
  errors_only?: boolean;
  sort_by?: 'start_time' | 'duration';
  sort_order?: 'asc' | 'desc';
}

export interface TraceListResponse {
  items: TraceSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface TraceEvent {
  id: number;
  name: string;
  timestamp: string | null;
  attributes: Record<string, unknown>;
}

export interface TraceSpan {
  span_id: string;
  parent_span_id: string | null;
  name: string;
  kind: number;
  kind_name: string;
  status_code: number;
  status: TraceSpanStatus;
  status_message: string | null;
  start_time: string | null;
  end_time: string | null;
  duration_ms: number | null;
  attributes: Record<string, unknown>;
  resource_attributes: Record<string, unknown>;
  scope_attributes: Record<string, unknown>;
  events: TraceEvent[];
}

export interface TraceDetail extends TraceSummary {
  resource_attributes: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  spans: TraceSpan[];
}

export interface TraceActivityPoint {
  timestamp: string;
  count: number;
}

export interface TraceStats {
  total_traces: number;
  total_spans: number;
  error_traces: number;
  error_spans: number;
  average_duration_ms: number | null;
  p95_duration_ms: number | null;
  distinct_services: number;
  recent_activity: TraceActivityPoint[];
}
