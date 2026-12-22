import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import {
  CheckCircle2,
  Info,
  Loader2,
  RefreshCw,
  Settings as SettingsIcon,
  Timer,
  XCircle,
} from 'lucide-react';

import { apiService } from '../services/api';
import type { HealthStatus, SettingsData } from '../types';

type LoadState = 'loading' | 'success' | 'error';
type CheckState = 'loading' | 'available' | 'unavailable' | 'not-verified';

export default function Settings() {
  const [loadState, setLoadState] = useState<LoadState>('loading');
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthState, setHealthState] = useState<CheckState>('loading');
  const [metricsState, setMetricsState] = useState<CheckState>('loading');
  const [instrumentationState, setInstrumentationState] =
    useState<CheckState>('loading');
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;

    void apiService.getSettings().then(
      (settingsResult) => {
        if (cancelled) return;
        setSettings(settingsResult);
        setLoadState('success');
      },
      (reason: unknown) => {
        if (cancelled) return;
        console.error('Failed to load settings:', reason);
        setError('Could not load configuration from the backend.');
        setLoadState('error');
      },
    );

    void apiService.getHealth().then(
      (healthResult) => {
        if (cancelled) return;
        setHealth(healthResult);
        setHealthState('available');
      },
      (reason: unknown) => {
        if (cancelled) return;
        console.error('Failed to check backend health:', reason);
        setHealth(null);
        setHealthState('unavailable');
      },
    );

    void apiService.getMetrics().then(
      (metricsText) => {
        if (cancelled) return;
        setMetricsState('available');
        setInstrumentationState(
          metricsText.includes('# prometheus_client not installed')
            ? 'unavailable'
            : 'available',
        );
      },
      (reason: unknown) => {
        if (cancelled) return;
        console.error('Failed to check metrics endpoint:', reason);
        setMetricsState('unavailable');
        setInstrumentationState('not-verified');
      },
    );

    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  const retry = () => {
    setLoadState('loading');
    setHealthState('loading');
    setMetricsState('loading');
    setInstrumentationState('loading');
    setError(null);
    setReloadKey((current) => current + 1);
  };

  return (
    <div className="dashboard-stack">
      <div className="page-intro">
        <div>
          <p className="eyebrow">SYSTEM CONFIGURATION</p>
          <h1 className="page-heading">System Settings</h1>
          <p className="page-description">
            Read-only application configuration and live service health.
          </p>
        </div>
        <div className="simulation-label">
          <SettingsIcon size={14} />
          READ-ONLY
        </div>
      </div>

      {loadState === 'loading' && (
        <div className="loading-state" role="status">
          <Loader2 className="spinner" size={24} />
          <p>Loading configuration...</p>
        </div>
      )}

      {loadState === 'error' && (
        <div className="error-message" role="alert">
          <XCircle size={20} />
          <span>{error}</span>
          <button type="button" className="retry-button" onClick={retry}>
            <RefreshCw size={16} />
            Retry
          </button>
        </div>
      )}

      {(healthState === 'unavailable' || metricsState === 'unavailable') && (
        <div className="error-message" role="status">
          <Info size={20} />
          <span>One or more live service checks are unavailable.</span>
          <button type="button" className="retry-button" onClick={retry}>
            <RefreshCw size={16} />
            Retry checks
          </button>
        </div>
      )}

      {settings && (
        <>
          <section className="settings-section">
            <div className="section-heading">
              <h3 className="section-heading-title">Application Information</h3>
            </div>
            <div className="settings-grid">
              <Setting label="Application Name" value={settings.app_name} />
              <Setting label="Version" value={settings.app_version} />
              <Setting label="Environment" value={settings.environment} />
              <Setting
                label="Description"
                value={settings.app_description}
                fullWidth
              />
            </div>
          </section>

          <section className="settings-section">
            <div className="section-heading">
              <h3 className="section-heading-title">Inference Configuration</h3>
            </div>
            <div className="settings-grid">
              <Setting
                label="Supported Providers"
                value={settings.supported_providers.join(', ')}
              />
              <Setting
                label="Request Timeout"
                value={`${settings.vllm_request_timeout_seconds} seconds`}
                icon={<Timer size={15} />}
              />
              <div className="setting-item">
                <span className="setting-label">vLLM API Credential</span>
                <span
                  className={`setting-status ${
                    settings.vllm_api_key_configured
                      ? 'status-healthy'
                      : 'status-warning'
                  }`}
                >
                  {settings.vllm_api_key_configured ? (
                    <>
                      <CheckCircle2 size={15} />
                      Configured
                    </>
                  ) : (
                    <>
                      <Info size={15} />
                      Not configured
                    </>
                  )}
                </span>
              </div>
              <Setting
                label="Provider Selection"
                value="Selected per benchmark; no global default is configured."
                fullWidth
              />
            </div>
          </section>
        </>
      )}

      <section className="settings-section">
        <div className="section-heading">
          <h3 className="section-heading-title">Database Connectivity</h3>
        </div>
        <div className="settings-grid">
          <div className="setting-item">
            <span className="setting-label">Connection</span>
            <LiveStatus
              state={healthState}
              availableLabel={
                health?.database === 'healthy' ? 'Connected' : 'Unhealthy'
              }
              healthy={health?.database === 'healthy'}
            />
          </div>
          <div className="setting-item">
            <span className="setting-label">Check Source</span>
            <span className="setting-value">
              Live database query from the health endpoint
            </span>
          </div>
        </div>
      </section>

      <section className="settings-section">
        <div className="section-heading">
          <h3 className="section-heading-title">Monitoring Configuration</h3>
        </div>
        <div className="settings-grid">
          <div className="setting-item">
            <span className="setting-label">Metrics Instrumentation</span>
            <LiveStatus
              state={instrumentationState}
              availableLabel="Available"
              healthy
              unavailableLabel="Unavailable"
            />
          </div>
          <div className="setting-item">
            <span className="setting-label">Prometheus Client Library</span>
            {settings ? (
              <StaticStatus
                available={settings.prometheus_client_available}
                availableLabel="Installed"
                unavailableLabel="Not installed"
              />
            ) : (
              <span className="setting-value">Not verified</span>
            )}
          </div>
          <div className="setting-item">
            <span className="setting-label">
              Metrics Endpoint ({settings?.metrics_endpoint ?? '/metrics'})
            </span>
            <LiveStatus
              state={metricsState}
              availableLabel="Reachable"
              healthy
            />
          </div>
          <div className="setting-item">
            <span className="setting-label">Prometheus Server</span>
            <span className="setting-value">Not verified by this backend</span>
          </div>
        </div>
      </section>

      <section className="settings-section">
        <div className="section-heading">
          <h3 className="section-heading-title">Runtime Information</h3>
        </div>
        <div className="settings-grid">
          <div className="setting-item">
            <span className="setting-label">Backend Connection</span>
            <LiveStatus
              state={healthState}
              availableLabel="Connected"
              healthy
            />
          </div>
          {settings && (
            <Setting
              label="Application Environment"
              value={settings.environment}
            />
          )}
          <div className="setting-item">
            <span className="setting-label">Service Health</span>
            <LiveStatus
              state={healthState}
              availableLabel={health?.status ?? 'Unavailable'}
              healthy={health?.status === 'healthy'}
            />
          </div>
          <Setting
            label="Service"
            value={
              healthState === 'available'
                ? health?.service ?? 'Unknown'
                : 'Unavailable'
            }
          />
        </div>
      </section>

      <div className="settings-footer">
        <SettingsIcon size={14} />
        <span>
          Health indicators are fetched live. The Prometheus server itself is
          not checked here; credential values are never returned.
        </span>
      </div>
    </div>
  );
}

function Setting({
  label,
  value,
  fullWidth = false,
  icon,
}: {
  label: string;
  value: string;
  fullWidth?: boolean;
  icon?: ReactNode;
}) {
  return (
    <div className={`setting-item${fullWidth ? ' full-width' : ''}`}>
      <span className="setting-label">{label}</span>
      <span className="setting-value">
        {icon}
        {value}
      </span>
    </div>
  );
}

function StaticStatus({
  available,
  availableLabel,
  unavailableLabel,
}: {
  available: boolean;
  availableLabel: string;
  unavailableLabel: string;
}) {
  return (
    <span
      className={`setting-status ${
        available ? 'status-healthy' : 'status-unhealthy'
      }`}
    >
      {available ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
      {available ? availableLabel : unavailableLabel}
    </span>
  );
}

function LiveStatus({
  state,
  availableLabel,
  healthy,
  unavailableLabel = 'Unavailable',
}: {
  state: CheckState;
  availableLabel: string;
  healthy: boolean;
  unavailableLabel?: string;
}) {
  if (state === 'loading') {
    return (
      <span className="setting-status status-warning">
        <Loader2 className="spinner" size={15} />
        Checking
      </span>
    );
  }

  if (state === 'unavailable') {
    return (
      <span className="setting-status status-unhealthy">
        <XCircle size={15} />
        {unavailableLabel}
      </span>
    );
  }

  if (state === 'not-verified') {
    return (
      <span className="setting-status status-warning">
        <Info size={15} />
        Not verified
      </span>
    );
  }

  return (
    <span
      className={`setting-status ${
        healthy ? 'status-healthy' : 'status-warning'
      }`}
    >
      {healthy ? <CheckCircle2 size={15} /> : <Info size={15} />}
      {availableLabel}
    </span>
  );
}
