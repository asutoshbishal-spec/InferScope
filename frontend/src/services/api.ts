
import type {
  HealthStatus,
  BenchmarkCreate,
  BenchmarkResults,
  BenchmarkRun,
  InferenceListParams,
  InferenceRequest,
  InferenceRequestCreate,
  SettingsData,
  TelemetryStatusResponse,
  TelemetryOverviewResponse,
  TelemetryRange,
  TraceDetail,
  TraceListParams,
  TraceListResponse,
  TraceStats,
} from '../types';

const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

class ApiService {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint}`;

    const response = await fetch(url, {
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
      ...options,
    });

    if (!response.ok) {
      throw new Error(
        `HTTP error ${response.status}: ${response.statusText || 'Request failed'}`
      );
    }

    if (response.status === 204) {
      return null as T;
    }

    return response.json();
  }

  async getHealth(): Promise<HealthStatus> {
    return this.request<HealthStatus>('/api/v1/health');
  }

  async getInferenceRequests(
    params?: InferenceListParams
  ): Promise<InferenceRequest[]> {
    const queryParams = new URLSearchParams();

    if (params?.limit) {
      queryParams.append('limit', params.limit.toString());
    }

    if (params?.offset) {
      queryParams.append('offset', params.offset.toString());
    }

    if (params?.provider) {
      queryParams.append('provider', params.provider);
    }

    if (params?.model_name) {
      queryParams.append('model_name', params.model_name);
    }

    if (params?.status) {
      queryParams.append('status', params.status);
    }

    const query = queryParams.toString();
    const endpoint = `/api/v1/inference${query ? `?${query}` : ''}`;

    return this.request<InferenceRequest[]>(endpoint);
  }

  async getBenchmarks(params?: {
    limit?: number;
    offset?: number;
  }): Promise<BenchmarkRun[]> {
    const queryParams = new URLSearchParams();

    if (params?.limit) {
      queryParams.append('limit', params.limit.toString());
    }

    if (params?.offset) {
      queryParams.append('offset', params.offset.toString());
    }

    const query = queryParams.toString();

    return this.request<BenchmarkRun[]>(
      `/api/v1/benchmarks${query ? `?${query}` : ''}`
    );
  }

  async createBenchmark(data: BenchmarkCreate): Promise<BenchmarkRun> {
    return this.request<BenchmarkRun>('/api/v1/benchmarks', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async getBenchmarkResults(id: number): Promise<BenchmarkResults> {
    return this.request<BenchmarkResults>(
      `/api/v1/benchmarks/${id}/results`
    );
  }

  async getInferenceRequest(id: number): Promise<InferenceRequest> {
    return this.request<InferenceRequest>(`/api/v1/inference/${id}`);
  }

  async createInferenceRequest(
    data: InferenceRequestCreate
  ): Promise<InferenceRequest> {
    return this.request<InferenceRequest>('/api/v1/inference', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async deleteInferenceRequest(id: number): Promise<void> {
    return this.request<void>(`/api/v1/inference/${id}`, {
      method: 'DELETE',
    });
  }

  async getMetrics(): Promise<string> {
    const response = await fetch(`${this.baseUrl}/metrics`);

    if (!response.ok) {
      throw new Error(
        `HTTP error ${response.status}: ${response.statusText || 'Request failed'}`
      );
    }

    return response.text();
  }

  async getSettings(): Promise<SettingsData> {
    return this.request<SettingsData>('/api/v1/settings');
  }

  async getTelemetryStatus(): Promise<TelemetryStatusResponse> {
    return this.request<TelemetryStatusResponse>(
      '/api/v1/telemetry/status'
    );
  }

  async getTelemetryOverview(
    range: TelemetryRange = '1h'
  ): Promise<TelemetryOverviewResponse> {
    const queryParams = new URLSearchParams({ range });

    return this.request<TelemetryOverviewResponse>(
      `/api/v1/telemetry/overview?${queryParams.toString()}`
    );
  }

  async getTraces(
    params: TraceListParams = {},
    signal?: AbortSignal
  ): Promise<TraceListResponse> {
    const queryParams = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== '') {
        queryParams.set(key, String(value));
      }
    });
    const query = queryParams.toString();
    return this.request<TraceListResponse>(
      `/api/v1/traces/${query ? `?${query}` : ''}`,
      { signal }
    );
  }

  async getTrace(traceId: string, signal?: AbortSignal): Promise<TraceDetail> {
    return this.request<TraceDetail>(`/api/v1/traces/${encodeURIComponent(traceId)}`, {
      signal,
    });
  }

  async getTraceStats(signal?: AbortSignal): Promise<TraceStats> {
    return this.request<TraceStats>('/api/v1/traces/stats', { signal });
  }
}

// IMPORTANT: This export must remain outside the ApiService class.
export const apiService = new ApiService(API_URL);
