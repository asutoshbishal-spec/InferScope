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
