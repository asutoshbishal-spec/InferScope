import { CircleDot, Trash2 } from 'lucide-react';
import type { InferenceRequest } from '../types';
import { formatDate, formatLatency } from '../utils/formatters';

interface RecentInferencesTableProps {
  requests: InferenceRequest[];
  onDelete?: (id: number) => void;
  loading?: boolean;
  error?: string | null;
}

export default function RecentInferencesTable({
  requests,
  onDelete,
  loading = false,
  error = null,
}: RecentInferencesTableProps) {
  return (
    <section className="dashboard-panel table-panel">
      <div className="panel-header">
        <div>
          <h3 className="panel-heading">INFERENCE REQUEST REGISTRY</h3>
          <p className="panel-subtitle">
            Latest 10 records from the latest 100 retrieved from the backend.
          </p>
        </div>

        <span className="simulation-label" style={{ borderColor: 'rgba(49,216,242,.2)', color: '#65dcec' }}>
          DATABASE RECORDS
        </span>
      </div>

      {loading ? (
        <div className="table-empty">Loading inference records...</div>
      ) : error ? (
        <div className="table-empty">Inference records could not be loaded.</div>
      ) : requests.length === 0 ? (
        <div className="table-empty">
          No inference requests found. Submit a request to populate this registry.
        </div>
      ) : (
        <div className="table-scroll">
          <table className="inference-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Provider</th>
                <th>Model</th>
                <th>Status</th>
                <th style={{ textAlign: 'right' }}>Input tokens</th>
                <th style={{ textAlign: 'right' }}>Output tokens</th>
                <th style={{ textAlign: 'right' }}>Latency</th>
                <th>Created</th>
                {onDelete && <th>Action</th>}
              </tr>
            </thead>

            <tbody>
              {requests.map((request) => (
                <tr key={request.id}>
                  <td className="inference-id">#{request.id}</td>
                  <td>{request.provider}</td>
                  <td>
                    <span className="model-name" title={request.model_name}>
                      {request.model_name}
                    </span>
                  </td>
                  <td>
                    <span className={`status-badge ${request.status}`}>
                      <CircleDot size={9} />
                      {request.status}
                    </span>
                  </td>
                  <td className="numeric">{request.input_tokens.toLocaleString()}</td>
                  <td className="numeric">{request.output_tokens.toLocaleString()}</td>
                  <td className="numeric">{formatLatency(request.total_latency_ms)}</td>
                  <td>{formatDate(request.created_at)}</td>
                  {onDelete && (
                    <td>
                      <button
                        type="button"
                        className="table-action"
                        title={`Delete inference request ${request.id}`}
                        aria-label={`Delete inference request ${request.id}`}
                        onClick={() => onDelete(request.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}