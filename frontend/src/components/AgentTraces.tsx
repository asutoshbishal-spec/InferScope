import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import {
  AlertCircle,
  ChevronDown,
  ChevronRight,
  Database,
  RefreshCw,
  Search,
  X,
} from 'lucide-react';
import { apiService } from '../services/api';
import type {
  TraceDetail,
  TraceListParams,
  TraceSpan,
  TraceStats,
  TraceStatus,
  TraceSummary,
} from '../types';

type FilterForm = {
  search: string;
  service_name: string;
  operation_name: string;
  status: '' | TraceStatus;
  min_duration_ms: string;
  max_duration_ms: string;
  start_time_from: string;
  start_time_to: string;
  errors_only: boolean;
  sort_by: 'start_time' | 'duration';
  sort_order: 'asc' | 'desc';
};

const emptyFilters: FilterForm = {
  search: '',
  service_name: '',
  operation_name: '',
  status: '',
  min_duration_ms: '',
  max_duration_ms: '',
  start_time_from: '',
  start_time_to: '',
  errors_only: false,
  sort_by: 'start_time',
  sort_order: 'desc',
};

function formatDuration(value: number | null): string {
  if (value === null) return 'Unavailable';
  if (value < 1000) return `${value.toFixed(value < 10 ? 2 : 1)} ms`;
  return `${(value / 1000).toFixed(2)} s`;
}

function formatTimestamp(value: string | null): string {
  if (!value) return 'Unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function statusClass(status: string | null): string {
  return status === 'ERROR' ? 'trace-status trace-status-error' :
    status === 'OK' ? 'trace-status trace-status-ok' : 'trace-status trace-status-unset';
}

function traceOutcomeDescription(trace: TraceDetail): string {
  const failedSpans = `${trace.error_count} span${trace.error_count === 1 ? '' : 's'} reported errors`;
  if (trace.status === 'OK') {
    return trace.error_count > 0
      ? `The root operation explicitly succeeded; ${failedSpans}.`
      : 'The root operation explicitly reported success.';
  }
  if (trace.status === 'ERROR') {
    return `The root operation explicitly reported failure; ${failedSpans}.`;
  }
  if (trace.status === 'UNSET') {
    return 'The root span status is unset. Success is not inferred from an unset status.';
  }
  return 'The root span has not arrived, so the trace outcome is not available.';
}

function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <article className="trace-stat-card">
      <span className="trace-stat-label">{label}</span>
      <strong className="trace-stat-value">{value}</strong>
      {hint && <span className="trace-stat-hint">{hint}</span>}
    </article>
  );
}

function AttributeBlock({ title, value }: { title: string; value: unknown }) {
  return (
    <section className="trace-attribute-block">
      <h4>{title}</h4>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </section>
  );
}

function buildTraceParams(filters: FilterForm, limit: number, offset: number): TraceListParams {
  const params: TraceListParams = {
    limit,
    offset,
    sort_by: filters.sort_by,
    sort_order: filters.sort_order,
  };
  if (filters.search.trim()) params.search = filters.search.trim();
  if (filters.service_name.trim()) params.service_name = filters.service_name.trim();
  if (filters.operation_name.trim()) params.operation_name = filters.operation_name.trim();
  if (filters.status) params.status = filters.status;
  if (filters.min_duration_ms !== '') params.min_duration_ms = Number(filters.min_duration_ms);
  if (filters.max_duration_ms !== '') params.max_duration_ms = Number(filters.max_duration_ms);
  if (filters.start_time_from) params.start_time_from = new Date(filters.start_time_from).toISOString();
  if (filters.start_time_to) params.start_time_to = new Date(filters.start_time_to).toISOString();
  if (filters.errors_only) params.errors_only = true;
  return params;
}

function TraceTree({
  trace,
  selectedSpanId,
  onSelectSpan,
}: {
  trace: TraceDetail;
  selectedSpanId: string | null;
  onSelectSpan: (span: TraceSpan) => void;
}) {
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
  const byId = useMemo(() => new Map(trace.spans.map((span) => [span.span_id, span])), [trace.spans]);
  const children = useMemo(() => {
    const result = new Map<string, TraceSpan[]>();
    trace.spans.forEach((span) => {
      if (span.parent_span_id && byId.has(span.parent_span_id)) {
        const group = result.get(span.parent_span_id) ?? [];
        group.push(span);
        result.set(span.parent_span_id, group);
      }
    });
    result.forEach((group) => group.sort((a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? '')));
    return result;
  }, [byId, trace.spans]);

  const roots = useMemo(
    () => trace.spans
      .filter((span) => !span.parent_span_id || !byId.has(span.parent_span_id))
      .sort((a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? '')),
    [byId, trace.spans]
  );

  const renderNode = (span: TraceSpan, depth: number, visited: Set<string>): ReactNode => {
    if (visited.has(span.span_id)) return null;
    visited.add(span.span_id);
    const nested = children.get(span.span_id) ?? [];
    const isCollapsed = collapsed.has(span.span_id);
    const isOrphan = Boolean(span.parent_span_id && !byId.has(span.parent_span_id));
    return (
      <div className="trace-tree-node" key={span.span_id}>
        <div className={`trace-tree-row ${selectedSpanId === span.span_id ? 'selected' : ''}`}>
          <span className="trace-tree-indent" style={{ width: `${depth * 17}px` }} />
          <button
            type="button"
            className="trace-tree-expand"
            aria-label={`${isCollapsed ? 'Expand' : 'Collapse'} ${span.name}`}
            aria-expanded={!isCollapsed}
            disabled={nested.length === 0}
            onClick={() => setCollapsed((current) => {
              const next = new Set(current);
              if (next.has(span.span_id)) next.delete(span.span_id);
              else next.add(span.span_id);
              return next;
            })}
          >
            {nested.length > 0 ? (isCollapsed ? <ChevronRight size={14} /> : <ChevronDown size={14} />) : <span />}
          </button>
          <button
            type="button"
            className="trace-tree-select"
            onClick={() => onSelectSpan(span)}
            aria-current={selectedSpanId === span.span_id ? 'true' : undefined}
          >
            <span className="trace-tree-name" title={span.name}>{span.name || '(unnamed span)'}</span>
            <span className="trace-tree-kind">{span.kind_name.replace('SPAN_KIND_', '').toLowerCase()}</span>
          </button>
          <span className={statusClass(span.status === 'STATUS_CODE_ERROR' ? 'ERROR' : span.status === 'STATUS_CODE_OK' ? 'OK' : 'UNSET')}>
            {span.status === 'STATUS_CODE_ERROR' ? 'error' : span.status === 'STATUS_CODE_OK' ? 'ok' : 'unset'}
          </span>
          <span className="trace-tree-duration">{formatDuration(span.duration_ms)}</span>
        </div>
        {isOrphan && <p className="trace-orphan-note">Parent {span.parent_span_id} has not arrived</p>}
        {!isCollapsed && nested.map((child) => renderNode(child, depth + 1, visited))}
      </div>
    );
  };

  const visited = new Set<string>();
  const tree = roots.map((root) => renderNode(root, 0, visited));
  const unlinked = trace.spans.filter((span) => !visited.has(span.span_id));

  return (
    <div className="trace-tree" role="tree" aria-label="Span hierarchy">
      {tree}
      {unlinked.length > 0 && (
        <div className="trace-unlinked-group">
          <p className="trace-orphan-note">Unlinked spans</p>
          {unlinked.map((span) => renderNode(span, 0, visited))}
        </div>
      )}
      {trace.spans.length === 0 && <p className="trace-muted">This trace has no spans.</p>}
    </div>
  );
}

function SpanTimeline({ trace }: { trace: TraceDetail }) {
  if (trace.start_time === null || trace.duration_ms === null || trace.duration_ms <= 0) {
    return <p className="trace-muted">Timeline positioning is unavailable because this trace has incomplete or zero-width timestamps.</p>;
  }
  const traceStart = new Date(trace.start_time).getTime();
  const byId = new Map(trace.spans.map((span) => [span.span_id, span]));
  const timelineSpans = [...trace.spans].sort((a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? ''));

  const depthOf = (span: TraceSpan): number => {
    let depth = 0;
    let parent = span.parent_span_id;
    const seen = new Set([span.span_id]);
    while (parent && byId.has(parent) && !seen.has(parent)) {
      seen.add(parent);
      depth += 1;
      parent = byId.get(parent)?.parent_span_id ?? null;
    }
    return depth;
  };

  return (
    <div className="trace-waterfall" role="img" aria-label="Span waterfall timeline scaled to trace duration">
      <div className="trace-waterfall-axis"><span>Trace start</span><span>{formatDuration(trace.duration_ms)}</span></div>
      {timelineSpans.map((span) => {
        const startOffset = span.start_time ? new Date(span.start_time).getTime() - traceStart : null;
        const left = startOffset !== null ? Math.max(0, (startOffset / (trace.duration_ms ?? 1)) * 100) : 0;
        const width = span.duration_ms === null ? 0 : Math.max(0, (span.duration_ms / (trace.duration_ms ?? 1)) * 100);
        const status = span.status === 'STATUS_CODE_ERROR' ? 'ERR' : span.status === 'STATUS_CODE_OK' ? 'OK' : 'UNSET';
        return (
          <div className="trace-waterfall-row" key={span.span_id}>
            <span className="trace-waterfall-label" style={{ paddingLeft: `${Math.min(depthOf(span), 8) * 12}px` }} title={span.name}>
              {span.name || '(unnamed span)'}
            </span>
            <span className="trace-waterfall-track">
              {span.start_time && (
                <span
                  className={`trace-waterfall-bar ${span.status === 'STATUS_CODE_ERROR' ? 'error' : ''}`}
                  style={{ left: `${left}%`, width: `${width}%` }}
                  title={`${span.name}: starts ${formatDuration(new Date(span.start_time).getTime() - traceStart)}, duration ${formatDuration(span.duration_ms)}`}
                />
              )}
            </span>
            <span className={`trace-waterfall-status ${status === 'ERR' ? 'error' : ''}`}>{status}</span>
            <span className="trace-waterfall-offset">{startOffset === null ? '—' : formatDuration(startOffset)}</span>
            <span className="trace-waterfall-duration">{formatDuration(span.duration_ms)}</span>
          </div>
        );
      })}
    </div>
  );
}

function SpanDetails({ span }: { span: TraceSpan }) {
  const exceptions = span.events.filter((event) => event.name.toLowerCase() === 'exception');
  return (
    <div className="trace-span-detail">
      <div className="trace-detail-heading">
        <div>
          <p className="eyebrow">SELECTED SPAN</p>
          <h3>{span.name || '(unnamed span)'}</h3>
          <p className="trace-mono">{span.span_id}</p>
        </div>
        <span className={statusClass(span.status === 'STATUS_CODE_ERROR' ? 'ERROR' : span.status === 'STATUS_CODE_OK' ? 'OK' : 'UNSET')}>
          {span.status.replace('STATUS_CODE_', '').toLowerCase()}
        </span>
      </div>
      <dl className="trace-detail-grid">
        <div><dt>Parent span ID</dt><dd className="trace-mono">{span.parent_span_id ?? 'Root span'}</dd></div>
        <div><dt>Kind</dt><dd>{span.kind_name.replace('SPAN_KIND_', '').toLowerCase()}</dd></div>
        <div><dt>Start time</dt><dd>{formatTimestamp(span.start_time)}</dd></div>
        <div><dt>End time</dt><dd>{formatTimestamp(span.end_time)}</dd></div>
        <div><dt>Duration</dt><dd>{formatDuration(span.duration_ms)}</dd></div>
        <div><dt>Status message</dt><dd>{span.status_message ?? 'None recorded'}</dd></div>
      </dl>
      {exceptions.length > 0 && (
        <section className="trace-exceptions">
          <h4>Exception events ({exceptions.length})</h4>
          {exceptions.map((event) => (
            <div className="trace-event-card" key={event.id}>
              <strong>{String(event.attributes['exception.type'] ?? 'Exception')}</strong>
              <span>{String(event.attributes['exception.message'] ?? event.name)}</span>
              {event.attributes['exception.stacktrace'] && <pre>{String(event.attributes['exception.stacktrace'])}</pre>}
              <small>{formatTimestamp(event.timestamp)}</small>
            </div>
          ))}
        </section>
      )}
      <div className="trace-attribute-grid">
        <AttributeBlock title="Span attributes" value={span.attributes} />
        <AttributeBlock title="Resource attributes" value={span.resource_attributes} />
        <AttributeBlock title="Instrumentation scope" value={span.scope_attributes} />
      </div>
      <section className="trace-events-list">
        <h4>Events ({span.events.length})</h4>
        {span.events.length === 0 ? <p className="trace-muted">No events recorded for this span.</p> : span.events.map((event) => (
          <article className="trace-event-card" key={event.id}>
            <div><strong>{event.name || '(unnamed event)'}</strong><time>{formatTimestamp(event.timestamp)}</time></div>
            <pre>{JSON.stringify(event.attributes, null, 2)}</pre>
          </article>
        ))}
      </section>
    </div>
  );
}

export default function AgentTraces() {
  const [form, setForm] = useState<FilterForm>(emptyFilters);
  const [filters, setFilters] = useState<FilterForm>(emptyFilters);
  const [pageSize, setPageSize] = useState(25);
  const [offset, setOffset] = useState(0);
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [stats, setStats] = useState<TraceStats | null>(null);
  const [statsLoading, setStatsLoading] = useState(true);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [selectedTrace, setSelectedTrace] = useState<TraceDetail | null>(null);
  const [selectedSpanId, setSelectedSpanId] = useState<string | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailVersion, setDetailVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    apiService.getTraces(buildTraceParams(filters, pageSize, offset), controller.signal)
      .then((response) => {
        setTraces(response.items);
        setTotal(response.total);
        setHasMore(response.has_more);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setListError(error instanceof Error ? error.message : 'Could not load traces.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setListLoading(false);
      });
    return () => controller.abort();
  }, [filters, offset, pageSize, refreshVersion]);

  useEffect(() => {
    const controller = new AbortController();
    apiService.getTraceStats(controller.signal)
      .then(setStats)
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setStatsError(error instanceof Error ? error.message : 'Could not load trace statistics.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setStatsLoading(false);
      });
    return () => controller.abort();
  }, [refreshVersion]);

  useEffect(() => {
    if (!selectedTraceId) return;
    const controller = new AbortController();
    apiService.getTrace(selectedTraceId, controller.signal)
      .then((trace) => {
        setSelectedTrace(trace);
        setSelectedSpanId(trace.spans[0]?.span_id ?? null);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setDetailError(error instanceof Error ? error.message : 'Could not load trace details.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setDetailLoading(false);
      });
    return () => controller.abort();
  }, [selectedTraceId, detailVersion]);

  const selectedSpan = selectedTrace?.spans.find((span) => span.span_id === selectedSpanId) ?? null;
  const setField = <K extends keyof FilterForm>(key: K, value: FilterForm[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
  };
  const applyFilters = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setListLoading(true);
    setListError(null);
    setFilters({ ...form });
    setOffset(0);
  };
  const clearFilters = () => {
    setListLoading(true);
    setListError(null);
    setForm(emptyFilters);
    setFilters(emptyFilters);
    setOffset(0);
  };
  const refresh = () => {
    setListLoading(true);
    setListError(null);
    setStatsLoading(true);
    setStatsError(null);
    setRefreshVersion((current) => current + 1);
    if (selectedTraceId) {
      setDetailLoading(true);
      setDetailError(null);
      setDetailVersion((current) => current + 1);
    }
  };
  const openTrace = (traceId: string) => {
    setSelectedTrace(null);
    setSelectedSpanId(null);
    setDetailLoading(true);
    setDetailError(null);
    setSelectedTraceId(traceId);
    setDetailVersion((current) => current + 1);
  };
  const closeTrace = () => {
    setSelectedTraceId(null);
    setSelectedTrace(null);
    setSelectedSpanId(null);
    setDetailLoading(false);
    setDetailError(null);
  };
  const changePageSize = (value: number) => {
    setListLoading(true);
    setListError(null);
    setPageSize(value);
    setOffset(0);
  };
  const changeOffset = (value: (current: number) => number) => {
    setListLoading(true);
    setListError(null);
    setOffset(value);
  };

  const statsText = (value: number | null | undefined, formatter: (number: number) => string) =>
    statsLoading ? 'Loading…' : value === null || value === undefined ? 'Unavailable' : formatter(value);

  return (
    <div className="agent-traces-page">
      <div className="page-intro trace-page-intro">
        <div>
          <p className="eyebrow">DISTRIBUTED EXECUTION</p>
          <h1 className="page-heading">Agent Traces</h1>
          <p className="page-description">Inspect persisted OpenTelemetry traces, span relationships, timing, and exception details.</p>
        </div>
        <button type="button" className="header-action-button trace-refresh" onClick={refresh} aria-label="Refresh traces and statistics" title="Refresh">
          <RefreshCw size={16} /> Refresh
        </button>
      </div>

      <section className="trace-stats-grid" aria-label="Trace statistics">
        <StatCard label="Total traces" value={statsText(stats?.total_traces, (value) => value.toLocaleString())} />
        <StatCard label="Total spans" value={statsText(stats?.total_spans, (value) => value.toLocaleString())} />
        <StatCard label="Failed root operations" hint="Root span status is ERROR" value={statsText(stats?.error_traces, (value) => value.toLocaleString())} />
        <StatCard label="Failed spans" hint="Individual spans with ERROR status" value={statsText(stats?.error_spans, (value) => value.toLocaleString())} />
        <StatCard label="Average duration" value={statsText(stats?.average_duration_ms, formatDuration)} />
        <StatCard label="P95 duration" value={statsText(stats?.p95_duration_ms, formatDuration)} />
        <StatCard label="Services" value={statsText(stats?.distinct_services, (value) => value.toLocaleString())} />
      </section>
      {statsError && <p className="trace-inline-error"><AlertCircle size={15} /> Statistics unavailable: {statsError}</p>}

      <section className="dashboard-panel trace-filter-panel">
        <div className="panel-header">
          <div><h3 className="panel-heading">FILTER TRACES</h3><p className="panel-subtitle">Filters run in PostgreSQL and use server-side pagination.</p></div>
          <button type="button" className="filter-clear-btn" onClick={clearFilters}><X size={14} /> Clear filters</button>
        </div>
        <form className="trace-filter-grid" onSubmit={applyFilters}>
          <label className="filter-field">Search trace, service, or operation<input value={form.search} onChange={(event) => setField('search', event.target.value)} placeholder="Search by name or trace ID" /></label>
          <label className="filter-field">Service name<input value={form.service_name} onChange={(event) => setField('service_name', event.target.value)} placeholder="Filter service" /></label>
          <label className="filter-field">Root operation<input value={form.operation_name} onChange={(event) => setField('operation_name', event.target.value)} placeholder="Search operation" /></label>
          <label className="filter-field">Root status<select value={form.status} onChange={(event) => setField('status', event.target.value as FilterForm['status'])}><option value="">All root statuses</option><option value="ERROR">Failed</option><option value="OK">Succeeded</option><option value="UNSET">Unset</option></select></label>
          <label className="filter-field">Min duration (ms)<input type="number" min="0" step="any" value={form.min_duration_ms} onChange={(event) => setField('min_duration_ms', event.target.value)} /></label>
          <label className="filter-field">Max duration (ms)<input type="number" min="0" step="any" value={form.max_duration_ms} onChange={(event) => setField('max_duration_ms', event.target.value)} /></label>
          <label className="filter-field">From<input type="datetime-local" value={form.start_time_from} onChange={(event) => setField('start_time_from', event.target.value)} /></label>
          <label className="filter-field">To<input type="datetime-local" value={form.start_time_to} onChange={(event) => setField('start_time_to', event.target.value)} /></label>
          <label className="filter-field">Sort by<select value={form.sort_by} onChange={(event) => setField('sort_by', event.target.value as FilterForm['sort_by'])}><option value="start_time">Start time</option><option value="duration">Duration</option></select></label>
          <label className="filter-field">Order<select value={form.sort_order} onChange={(event) => setField('sort_order', event.target.value as FilterForm['sort_order'])}><option value="desc">Descending</option><option value="asc">Ascending</option></select></label>
          <label className="trace-checkbox-field"><input type="checkbox" checked={form.errors_only} onChange={(event) => setField('errors_only', event.target.checked)} /> Traces with failed spans</label>
          <button type="submit" className="benchmark-submit trace-apply"><Search size={15} /> Apply filters</button>
        </form>
      </section>

      <section className="dashboard-panel table-panel trace-list-panel">
        <div className="panel-header">
          <div><h3 className="panel-heading">TRACE EXPLORER</h3><p className="panel-subtitle">{listLoading ? 'Loading persisted trace summaries…' : listError ? 'Trace query failed' : `${total.toLocaleString()} matching traces`}</p></div>
          <select className="page-size-select" value={pageSize} onChange={(event) => changePageSize(Number(event.target.value))} aria-label="Trace page size">
            <option value={10}>10 per page</option><option value={25}>25 per page</option><option value={50}>50 per page</option><option value={100}>100 per page</option>
          </select>
        </div>
        {listLoading && <div className="table-empty"><RefreshCw size={24} className="spin" /><p>Loading traces from PostgreSQL…</p></div>}
        {!listLoading && listError && <div className="table-empty"><AlertCircle size={30} /><p>{listError}</p><button type="button" className="benchmark-submit" onClick={refresh}>Retry</button></div>}
        {!listLoading && !listError && traces.length === 0 && <div className="table-empty"><Database size={30} /><p>No persisted traces match these filters. Send OTLP HTTP JSON to the ingestion endpoint to populate this explorer.</p></div>}
        {!listLoading && !listError && traces.length > 0 && (
          <>
            <div className="table-scroll">
              <table className="inference-table trace-table">
                <thead><tr><th>Trace ID</th><th>Root operation</th><th>Service</th><th>Root status</th><th>Duration</th><th>Spans</th><th>Failed spans</th><th>Started</th></tr></thead>
                <tbody>{traces.map((trace) => (
                  <tr key={trace.trace_id} className={selectedTraceId === trace.trace_id ? 'selected' : ''}>
                    <td><button type="button" className="trace-id-button" title={trace.trace_id} aria-label={`Open trace ${trace.trace_id}`} onClick={() => openTrace(trace.trace_id)}>{trace.trace_id}</button></td>
                    <td>{trace.operation_name ?? 'Root span not received'}</td>
                    <td>{trace.service_name ?? 'Unknown service'}</td>
                    <td><span className={statusClass(trace.status)} title={trace.status ? `Root span status: ${trace.status}` : 'Root span not received'}>{trace.status ?? 'Unknown'}</span></td>
                    <td className="numeric">{formatDuration(trace.duration_ms)}</td>
                    <td className="numeric">{trace.span_count}</td>
                    <td className={`numeric ${trace.error_count > 0 ? 'trace-error-count' : ''}`}>{trace.error_count}</td>
                    <td>{formatTimestamp(trace.start_time)}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <div className="pagination-bar">
              <div className="pagination-info"><span className="pagination-label">Page {Math.floor(offset / pageSize) + 1}</span><span className="pagination-note">{total === 0 ? 0 : offset + 1}–{offset + traces.length} of {total}</span></div>
              <div className="pagination-controls"><button type="button" className="pagination-btn" disabled={offset === 0} onClick={() => changeOffset((current) => Math.max(0, current - pageSize))}>Previous</button><button type="button" className="pagination-btn" disabled={!hasMore} onClick={() => changeOffset((current) => current + pageSize)}>Next</button></div>
            </div>
          </>
        )}
      </section>

      {(selectedTraceId || detailLoading || detailError) && (
        <section className="dashboard-panel trace-inspector-panel" aria-live="polite">
          <div className="panel-header trace-inspector-header">
            <div><p className="eyebrow">TRACE INSPECTION</p><h2 className="trace-inspector-title">{selectedTrace?.operation_name ?? selectedTraceId}</h2></div>
            <button type="button" className="dialog-close" aria-label="Close trace details" onClick={closeTrace}><X size={19} /></button>
          </div>
          {detailLoading && <div className="table-empty"><RefreshCw size={24} className="spin" /><p>Loading all spans and events…</p></div>}
          {!detailLoading && detailError && <div className="table-empty"><AlertCircle size={28} /><p>{detailError}</p></div>}
          {!detailLoading && selectedTrace && (
            <>
              <div className="trace-summary-grid">
                <div><dt>Trace ID</dt><dd className="trace-mono">{selectedTrace.trace_id}</dd></div>
                <div><dt>Service</dt><dd>{selectedTrace.service_name ?? 'Unknown service'}</dd></div>
                <div><dt>Root operation</dt><dd>{selectedTrace.operation_name ?? 'Not received'}</dd></div>
                <div><dt>Root status</dt><dd><span className={statusClass(selectedTrace.status)}>{selectedTrace.status ?? 'Unknown'}</span></dd></div>
                <div><dt>Duration</dt><dd>{formatDuration(selectedTrace.duration_ms)}</dd></div>
                <div><dt>Start</dt><dd>{formatTimestamp(selectedTrace.start_time)}</dd></div>
                <div><dt>End</dt><dd>{formatTimestamp(selectedTrace.end_time)}</dd></div>
                <div><dt>Spans / failed spans</dt><dd>{selectedTrace.span_count} / {selectedTrace.error_count}</dd></div>
              </div>
              <p className="trace-status-context" aria-live="polite">{traceOutcomeDescription(selectedTrace)}</p>
              <div className="trace-inspection-columns">
                <section className="trace-inspection-card"><h3>Span hierarchy</h3><TraceTree trace={selectedTrace} selectedSpanId={selectedSpanId} onSelectSpan={(span) => setSelectedSpanId(span.span_id)} /></section>
                <section className="trace-inspection-card"><h3>Span timeline</h3><SpanTimeline trace={selectedTrace} /></section>
              </div>
              {selectedSpan ? <SpanDetails span={selectedSpan} /> : <p className="trace-muted">Select a span to inspect its attributes and events.</p>}
              <AttributeBlock title="Trace resource attributes" value={selectedTrace.resource_attributes} />
            </>
          )}
        </section>
      )}
    </div>
  );
}
