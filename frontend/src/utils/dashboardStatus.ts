import type { DashboardStatus } from '../types';

export interface DashboardStatusPresentation {
  label: string;
  indicatorClass: 'connected' | 'disconnected' | 'loading';
}

export const getDashboardStatusPresentation = (
  status: DashboardStatus,
): DashboardStatusPresentation => {
  if (status.api === 'checking') {
    return { label: 'CONNECTING TO BACKEND', indicatorClass: 'loading' };
  }

  if (status.api === 'disconnected') {
    return { label: 'BACKEND DISCONNECTED', indicatorClass: 'disconnected' };
  }

  if (status.database === 'unhealthy') {
    return { label: 'DATABASE UNAVAILABLE', indicatorClass: 'disconnected' };
  }

  if (status.service === 'degraded') {
    return { label: 'BACKEND DEGRADED', indicatorClass: 'disconnected' };
  }

  if (status.records === 'loading') {
    return { label: 'LOADING INFERENCE RECORDS', indicatorClass: 'loading' };
  }

  if (status.records === 'unavailable') {
    return {
      label: 'INFERENCE RECORDS UNAVAILABLE',
      indicatorClass: 'disconnected',
    };
  }

  return { label: 'API AND DATABASE HEALTHY', indicatorClass: 'connected' };
};
