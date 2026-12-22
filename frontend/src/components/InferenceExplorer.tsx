import { useEffect, useState, useRef } from 'react';
import {
  CircleDot,
  X,
  ChevronLeft,
  ChevronRight,
  Eye,
  RefreshCw,
  AlertCircle,
  Database,
} from 'lucide-react';

import { apiService } from '../services/api';
import type { InferenceRequest, InferenceListParams, InferenceStatus } from '../types';
import { formatDate, formatLatency } from '../utils/formatters';

type FilterState = {
  provider: string;
  model_name: string;
  status: string;
};

type ViewState = 'loading' | 'loaded' | 'error' | 'empty';

export default function InferenceExplorer() {
  const [requests, setRequests] = useState<InferenceRequest[]>([]);
  const [viewState, setViewState] = useState<ViewState>('loading');
  const [error, setError] = useState<string | null>(null);
  
  // Filters
  const [filters, setFilters] = useState<FilterState>({
    provider: '',
    model_name: '',
    status: '',
  });
  
  // Pagination
  const [offset, setOffset] = useState(0);
  const [pageSize, setPageSize] = useState(20);
  const [hasMore, setHasMore] = useState(false);
  
  // Request cancellation using ref
  const requestIdRef = useRef(0);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  
  // Details dialog
  const [selectedRequest, setSelectedRequest] = useState<InferenceRequest | null>(null);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [detailsError, setDetailsError] = useState<string | null>(null);
  const detailsRequestIdRef = useRef(0);

  const hasActiveFilters = filters.provider || filters.model_name || filters.status;

  useEffect(() => {
    const currentRequestId = ++requestIdRef.current;
    
    const fetchData = async () => {
      setViewState('loading');
      setError(null);
      
      try {
        // For page sizes below 100, fetch one extra to determine if there are more
        // For page size 100, fetch exactly 100 and conservatively assume more if we get 100
        const limit = pageSize < 100 ? pageSize + 1 : pageSize;
        
        const params: InferenceListParams = {
          limit,
          offset,
        };
        
        if (filters.provider) params.provider = filters.provider;
        if (filters.model_name) params.model_name = filters.model_name;
        if (filters.status) params.status = filters.status;
        
        const data = await apiService.getInferenceRequests(params);
        
        // Check if this is still the current request
        if (currentRequestId !== requestIdRef.current) {
          return;
        }
        
        if (pageSize < 100) {
          // Extra-record strategy for page sizes below 100
          if (data.length > pageSize) {
            setHasMore(true);
            setRequests(data.slice(0, pageSize));
          } else {
            setHasMore(false);
            setRequests(data);
          }
        } else {
          // For page size 100, conservatively set hasMore when we get exactly 100 records
          setHasMore(data.length === pageSize);
          setRequests(data);
        }
        
        if (data.length === 0) {
          setViewState('empty');
        } else {
          setViewState('loaded');
        }
      } catch (err) {
        if (currentRequestId !== requestIdRef.current) {
          return;
        }
        
        console.error('Failed to fetch inference requests:', err);
        setError('Could not load inference records from the backend.');
        setViewState('error');
      }
    };
    
    fetchData();
    
    // Cleanup: invalidate pending responses when component unmounts or effect is superseded
    return () => {
      requestIdRef.current = currentRequestId + 1;
    };
  }, [filters, offset, pageSize, hasActiveFilters, refreshTrigger]);

  const handleFilterChange = (key: keyof FilterState, value: string) => {
    setFilters((prev) => ({ ...prev, [key]: value }));
    setOffset(0); // Reset pagination when filters change
  };

  const handleClearFilters = () => {
    setFilters({ provider: '', model_name: '', status: '' });
    setOffset(0);
  };

  const handlePreviousPage = () => {
    if (offset > 0) {
      setOffset((prev) => Math.max(0, prev - pageSize));
    }
  };

  const handleNextPage = () => {
    if (hasMore) {
      setOffset((prev) => prev + pageSize);
    }
  };

  const handlePageSizeChange = (newSize: number) => {
    setPageSize(newSize);
    setOffset(0);
  };

  const handleRetry = () => {
    // Trigger re-fetch by incrementing refresh trigger
    setRefreshTrigger((prev) => prev + 1);
  };

  const handleViewDetails = async (id: number) => {
    const currentRequestId = ++detailsRequestIdRef.current;
    setDetailsLoading(true);
    setDetailsError(null);
    
    try {
      const request = await apiService.getInferenceRequest(id);
      
      // Only update if this is still the current request
      if (currentRequestId === detailsRequestIdRef.current) {
        setSelectedRequest(request);
        setDetailsLoading(false);
      }
    } catch (err) {
      // Only update if this is still the current request
      if (currentRequestId === detailsRequestIdRef.current) {
        console.error(`Failed to fetch inference request ${id}:`, err);
        setDetailsError('Could not load request details.');
        setDetailsLoading(false);
      }
    }
  };

  const handleCloseDetails = () => {
    // Invalidate any pending details request
    detailsRequestIdRef.current++;
    setSelectedRequest(null);
    setDetailsError(null);
    setDetailsLoading(false);
  };

  const statusOptions: InferenceStatus[] = ['queued', 'running', 'completed', 'failed'];

  return (
    <div className="inference-explorer">
      {/* Page header */}
      <div className="page-intro">
        <div>
          <p className="eyebrow">INFERENCE OPERATIONS</p>
          <h1 className="page-heading">Inference Explorer</h1>
          <p className="page-description">
            Browse and search inference request records from the PostgreSQL database.
          </p>
        </div>
      </div>

      {/* Filters panel */}
      <section className="dashboard-panel" style={{ marginBottom: '21px' }}>
        <div className="panel-header">
          <div>
            <h3 className="panel-heading">FILTERS</h3>
            <p className="panel-subtitle">Narrow down inference records</p>
          </div>
          {hasActiveFilters && (
            <button
              type="button"
              className="filter-clear-btn"
              onClick={handleClearFilters}
              aria-label="Clear all filters"
            >
              <X size={14} />
              Clear filters
            </button>
          )}
        </div>
        
        <div className="filter-grid">
          <div className="filter-field">
            <label htmlFor="provider-filter">Provider</label>
            <input
              id="provider-filter"
              type="text"
              placeholder="e.g., openai, anthropic"
              value={filters.provider}
              onChange={(e) => handleFilterChange('provider', e.target.value)}
              aria-label="Filter by provider"
            />
          </div>
          
          <div className="filter-field">
            <label htmlFor="model-filter">Model name</label>
            <input
              id="model-filter"
              type="text"
              placeholder="e.g., gpt-4, claude-3"
              value={filters.model_name}
              onChange={(e) => handleFilterChange('model_name', e.target.value)}
              aria-label="Filter by model name"
            />
          </div>
          
          <div className="filter-field">
            <label htmlFor="status-filter">Status</label>
            <select
              id="status-filter"
              value={filters.status}
              onChange={(e) => handleFilterChange('status', e.target.value)}
              aria-label="Filter by status"
            >
              <option value="">All statuses</option>
              {statusOptions.map((status) => (
                <option key={status} value={status}>
                  {status.charAt(0).toUpperCase() + status.slice(1)}
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {/* Results panel */}
      <section className="dashboard-panel table-panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-heading">INFERENCE RECORDS</h3>
            <p className="panel-subtitle">
              {viewState === 'loaded' && (
                <>
                  Showing {requests.length} record{requests.length !== 1 ? 's' : ''} on this page
                </>
              )}
              {viewState === 'loading' && 'Loading records...'}
              {viewState === 'error' && 'Unable to load records'}
              {viewState === 'empty' && 'No records found'}
            </p>
          </div>
          
          <div className="panel-actions">
            <select
              value={pageSize}
              onChange={(e) => handlePageSizeChange(Number(e.target.value))}
              className="page-size-select"
              aria-label="Page size"
            >
              <option value={10}>10 per page</option>
              <option value={20}>20 per page</option>
              <option value={50}>50 per page</option>
              <option value={100}>100 per page</option>
            </select>
            
            <button
              type="button"
              className="header-action-button"
              onClick={handleRetry}
              aria-label="Refresh records"
              title="Refresh records"
            >
              <RefreshCw size={16} />
            </button>
          </div>
        </div>

        {/* Loading state */}
        {viewState === 'loading' && (
          <div className="table-empty">
            <div className="loading-spinner">
              <RefreshCw size={24} className="spin" />
            </div>
            <p>Loading inference records from the database...</p>
          </div>
        )}

        {/* Error state */}
        {viewState === 'error' && (
          <div className="table-empty">
            <AlertCircle size={32} style={{ color: 'var(--red)', marginBottom: '12px' }} />
            <p style={{ marginBottom: '12px' }}>{error}</p>
            <button
              type="button"
              className="benchmark-submit"
              onClick={handleRetry}
            >
              Retry
            </button>
          </div>
        )}

        {/* Empty state */}
        {viewState === 'empty' && (
          <div className="table-empty">
            <Database size={32} style={{ color: 'var(--text-muted)', marginBottom: '12px' }} />
            <p>
              {hasActiveFilters
                ? 'No inference records match your current filters. Try adjusting or clearing the filters.'
                : 'No inference records found in the database. Submit inference requests to populate this view.'}
            </p>
          </div>
        )}

        {/* Data table */}
        {viewState === 'loaded' && requests.length > 0 && (
          <>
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
                    <th>Actions</th>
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
                      <td>
                        <button
                          type="button"
                          className="table-action"
                          style={{ 
                            borderColor: 'rgba(66, 155, 255, 0.18)',
                            background: 'rgba(66, 155, 255, 0.05)',
                            color: '#73b9ff'
                          }}
                          title={`View details for inference request ${request.id}`}
                          aria-label={`View details for inference request ${request.id}`}
                          onClick={() => handleViewDetails(request.id)}
                        >
                          <Eye size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            <div className="pagination-bar">
              <div className="pagination-info">
                <span className="pagination-label">Page {Math.floor(offset / pageSize) + 1}</span>
                <span className="pagination-divider">•</span>
                <span className="pagination-note">
                  {offset + 1}-{offset + requests.length} displayed
                </span>
              </div>
              
              <div className="pagination-controls">
                <button
                  type="button"
                  className="pagination-btn"
                  onClick={handlePreviousPage}
                  disabled={offset === 0}
                  aria-label="Previous page"
                >
                  <ChevronLeft size={16} />
                  Previous
                </button>
                <button
                  type="button"
                  className="pagination-btn"
                  onClick={handleNextPage}
                  disabled={!hasMore}
                  aria-label="Next page"
                >
                  Next
                  <ChevronRight size={16} />
                </button>
              </div>
            </div>
          </>
        )}
      </section>

      {/* Details dialog */}
      {(selectedRequest !== null || detailsLoading || detailsError) && (
        <div 
          className="dialog-backdrop" 
          onClick={handleCloseDetails}
          role="dialog"
          aria-modal="true"
          aria-labelledby="dialog-title"
        >
          <div 
            className="dialog-panel" 
            onClick={(e) => e.stopPropagation()}
            role="document"
          >
            <div className="dialog-header">
              <div>
                <p className="eyebrow">INFERENCE REQUEST DETAILS</p>
                <h2 id="dialog-title" className="dialog-title">
                  {selectedRequest ? `#${selectedRequest.id}` : 'Loading...'}
                </h2>
              </div>
              <button
                type="button"
                className="dialog-close"
                onClick={handleCloseDetails}
                aria-label="Close dialog"
              >
                <X size={20} />
              </button>
            </div>
            
            <div className="dialog-content">
              {detailsLoading && (
                <div className="table-empty">
                  <div className="loading-spinner">
                    <RefreshCw size={24} className="spin" />
                  </div>
                  <p>Loading request details...</p>
                </div>
              )}
              
              {detailsError && !detailsLoading && (
                <div className="table-empty">
                  <AlertCircle size={32} style={{ color: 'var(--red)', marginBottom: '12px' }} />
                  <p style={{ marginBottom: '12px' }}>{detailsError}</p>
                  <button
                    type="button"
                    className="benchmark-submit"
                    onClick={handleCloseDetails}
                  >
                    Close
                  </button>
                </div>
              )}
              
              {selectedRequest && !detailsLoading && !detailsError && (
                <div className="dialog-grid">
                  <div className="dialog-field">
                    <label>Provider</label>
                    <p>{selectedRequest.provider}</p>
                  </div>
                  
                  <div className="dialog-field">
                    <label>Model name</label>
                    <p className="dialog-value">{selectedRequest.model_name}</p>
                  </div>
                  
                  <div className="dialog-field">
                    <label>Status</label>
                    <span className={`status-badge ${selectedRequest.status}`}>
                      <CircleDot size={9} />
                      {selectedRequest.status}
                    </span>
                  </div>
                  
                  <div className="dialog-field">
                    <label>Input tokens</label>
                    <p className="dialog-value numeric">{selectedRequest.input_tokens.toLocaleString()}</p>
                  </div>
                  
                  <div className="dialog-field">
                    <label>Output tokens</label>
                    <p className="dialog-value numeric">{selectedRequest.output_tokens.toLocaleString()}</p>
                  </div>
                  
                  <div className="dialog-field">
                    <label>Time to first token</label>
                    <p className="dialog-value numeric">{formatLatency(selectedRequest.time_to_first_token_ms)}</p>
                  </div>
                  
                  <div className="dialog-field">
                    <label>Total latency</label>
                    <p className="dialog-value numeric">{formatLatency(selectedRequest.total_latency_ms)}</p>
                  </div>
                  
                  <div className="dialog-field">
                    <label>Created at</label>
                    <p className="dialog-value">{formatDate(selectedRequest.created_at)}</p>
                  </div>
                </div>
              )}
            </div>
            
            <div className="dialog-footer">
              <button
                type="button"
                className="benchmark-submit"
                onClick={handleCloseDetails}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
