import type {
  HealthStatus,
  BenchmarkCreate,
  BenchmarkResults,
  BenchmarkRun,
  InferenceListParams,
  InferenceRequest,
  InferenceRequestCreate,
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
      throw new Error(`HTTP error! status: ${response.status}`);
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
    // Backend constraints: limit 1-100, offset >= 0
    if (params?.limit) queryParams.append('limit', params.limit.toString());
    if (params?.offset) queryParams.append('offset', params.offset.toString());
    // Backend constraints: provider 1-100 chars, model_name 1-255 chars, status 1-50 chars
    if (params?.provider) queryParams.append('provider', params.provider);
    if (params?.model_name) queryParams.append('model_name', params.model_name);
    if (params?.status) queryParams.append('status', params.status);

    const endpoint = `/api/v1/inference${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
    return this.request<InferenceRequest[]>(endpoint);
  }

  async getBenchmarks(params?: {
    limit?: number;
    offset?: number;
  }): Promise<BenchmarkRun[]> {
    const queryParams = new URLSearchParams();
    if (params?.limit) queryParams.append('limit', params.limit.toString());
    if (params?.offset) queryParams.append('offset', params.offset.toString());
    const query = queryParams.toString();
    return this.request<BenchmarkRun[]>(
      `/api/v1/benchmarks${query ? `?${query}` : ''}`,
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
      `/api/v1/benchmarks/${id}/results`,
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
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    return response.text();
  }
}

export const apiService = new ApiService(API_URL);
