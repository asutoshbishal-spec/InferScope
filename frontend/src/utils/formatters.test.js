import assert from 'node:assert/strict';
import test from 'node:test';

import { calculateStats, formatLatency } from './formatters.ts';
import { getDashboardStatusPresentation } from './dashboardStatus.ts';

const request = (total_latency_ms, status = 'completed') => ({
  id: 1,
  provider: 'test',
  model_name: 'test-model',
  status,
  input_tokens: 0,
  output_tokens: 0,
  time_to_first_token_ms: null,
  total_latency_ms,
  created_at: '2026-01-01T00:00:00Z',
});

test('average latency is unavailable when no valid measurements exist', () => {
  const stats = calculateStats([request(null), request(Number.NaN)]);

  assert.equal(stats.averageLatency, null);
  assert.equal(formatLatency(stats.averageLatency), 'N/A');
});

test('average latency includes only valid measurements', () => {
  const stats = calculateStats([
    request(100),
    request(null),
    request(200),
    request(Number.POSITIVE_INFINITY),
  ]);

  assert.equal(stats.averageLatency, 150);
});

test('dashboard status reports unhealthy database separately from API reachability', () => {
  const presentation = getDashboardStatusPresentation({
    api: 'connected',
    service: 'degraded',
    database: 'unhealthy',
    records: 'unavailable',
  });

  assert.deepEqual(presentation, {
    label: 'DATABASE UNAVAILABLE',
    indicatorClass: 'disconnected',
  });
});

test('dashboard status keeps record retrieval failure distinct from backend health', () => {
  const presentation = getDashboardStatusPresentation({
    api: 'connected',
    service: 'healthy',
    database: 'healthy',
    records: 'unavailable',
  });

  assert.deepEqual(presentation, {
    label: 'INFERENCE RECORDS UNAVAILABLE',
    indicatorClass: 'disconnected',
  });
});
