import type { InferenceRequest } from '../types';

export const formatNumber = (num: number): string => {
  if (num >= 1000000) {
    return `${(num / 1000000).toFixed(1)}M`;
  }
  if (num >= 1000) {
    return `${(num / 1000).toFixed(1)}K`;
  }
  return num.toString();
};

export const formatLatency = (ms: number | null): string => {
  if (ms === null || !Number.isFinite(ms) || ms < 0) return 'N/A';
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(2)}s`;
  }
  return `${ms.toFixed(0)}ms`;
};

export const formatDate = (dateString: string): string => {
  const date = new Date(dateString);
  return date.toLocaleString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

export const getStatusColor = (status: string): string => {
  switch (status) {
    case 'completed':
      return 'text-green-400 bg-green-500/10';
    case 'failed':
      return 'text-red-400 bg-red-500/10';
    case 'running':
      return 'text-blue-400 bg-blue-500/10';
    case 'queued':
      return 'text-yellow-400 bg-yellow-500/10';
    default:
      return 'text-slate-400 bg-slate-500/10';
  }
};

export const calculateStats = (requests: InferenceRequest[]) => {
  const totalRequests = requests.length;
  const successfulRequests = requests.filter((r) => r.status === 'completed').length;
  const failedRequests = requests.filter((r) => r.status === 'failed').length;
  
  const latencies = requests
    .map((r) => r.total_latency_ms)
    .filter(
      (latency): latency is number =>
        latency !== null && Number.isFinite(latency) && latency >= 0,
    );
  const averageLatency =
    latencies.length > 0
      ? latencies.reduce((sum, latency) => sum + latency, 0) / latencies.length
      : null;

  const totalInputTokens = requests.reduce((sum, r) => sum + r.input_tokens, 0);
  const totalOutputTokens = requests.reduce((sum, r) => sum + r.output_tokens, 0);

  return {
    totalRequests,
    successfulRequests,
    failedRequests,
    averageLatency,
    totalInputTokens,
    totalOutputTokens,
  };
};
