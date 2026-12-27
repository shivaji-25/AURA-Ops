import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

const SUMMARY_INTERVAL_MS = 5000;  // 6 KPI cards & top 5 active incidents (SQL aggregates only)
const METRICS_INTERVAL_MS = 15000; // 4 performance charts & service health matrix

/**
 * Tiered System Overview polling hook (decoupled from 3s live health polling).
 * - Summary & Activity: 10s
 * - Performance Metrics & Matrix: 15s (server caches Loki errors for 30s)
 * - Cancels obsolete requests on filter change/unmount.
 * - Guards against stale overwrites, hidden-tab waste, overlapping calls, and 401 loops.
 */
export function useOverviewData({
  enabled = true,
  service = 'api-gateway',
  windowMinutes = 15,
} = {}) {
  const [summary, setSummary] = useState(null);
  const [activity, setActivity] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const summaryAbortRef = useRef(null);
  const metricsAbortRef = useRef(null);
  const summaryInFlightRef = useRef(false);
  const metricsInFlightRef = useRef(false);
  const metricsReqSeqRef = useRef(0);
  const authStoppedRef = useRef(false);
  const mountedRef = useRef(true);

  const fetchSummaryAndActivity = useCallback(async ({ force = false } = {}) => {
    if (!enabled || authStoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (summaryInFlightRef.current) return;

    summaryInFlightRef.current = true;
    const ctrl = new AbortController();
    summaryAbortRef.current = ctrl;
    try {
      const [sum, act] = await Promise.all([
        api.overviewSummary(windowMinutes, { signal: ctrl.signal }),
        api.overviewActivity(5, { signal: ctrl.signal }),
      ]);
      if (!mountedRef.current || ctrl.signal.aborted) return;
      setSummary(sum);
      setActivity(act);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) {
        authStoppedRef.current = true;
        return;
      }
      if (!err?.status || err.status >= 500) {
        setBackendUnavailable(true);
      }
    } finally {
      if (summaryAbortRef.current === ctrl) summaryAbortRef.current = null;
      summaryInFlightRef.current = false;
    }
  }, [enabled, windowMinutes]);

  const fetchMetrics = useCallback(async ({ force = false, svc = service, win = windowMinutes } = {}) => {
    if (!enabled || authStoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (metricsInFlightRef.current && !force) return;

    if (metricsAbortRef.current) metricsAbortRef.current.abort();
    const ctrl = new AbortController();
    metricsAbortRef.current = ctrl;
    const seq = ++metricsReqSeqRef.current;
    metricsInFlightRef.current = true;
    setMetricsLoading(true);
    try {
      const ov = await api.telemetryOverview(svc, win, { signal: ctrl.signal });
      if (!mountedRef.current || ctrl.signal.aborted || seq !== metricsReqSeqRef.current) return;
      setMetrics(ov);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) {
        authStoppedRef.current = true;
        return;
      }
      if (!err?.status || err.status >= 500) {
        setBackendUnavailable(true);
      }
    } finally {
      if (metricsAbortRef.current === ctrl) metricsAbortRef.current = null;
      if (seq === metricsReqSeqRef.current) {
        metricsInFlightRef.current = false;
        setMetricsLoading(false);
      }
    }
  }, [enabled, service, windowMinutes]);

  // Reset auth-stopped flag when re-enabled (e.g., after re-login)
  useEffect(() => {
    if (enabled) authStoppedRef.current = false;
  }, [enabled, windowMinutes]);

  // Summary & activity 10s timer
  useEffect(() => {
    mountedRef.current = true;
    if (!enabled) return undefined;

    fetchSummaryAndActivity({ force: true });
    const sumTimer = setInterval(() => fetchSummaryAndActivity(), SUMMARY_INTERVAL_MS);

    const onWake = () => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        fetchSummaryAndActivity({ force: true });
        fetchMetrics({ force: true });
      }
    };
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onWake);
    if (typeof window !== 'undefined') window.addEventListener('focus', onWake);

    return () => {
      clearInterval(sumTimer);
      if (summaryAbortRef.current) summaryAbortRef.current.abort();
      if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onWake);
      if (typeof window !== 'undefined') window.removeEventListener('focus', onWake);
    };
  }, [enabled, fetchSummaryAndActivity, fetchMetrics]);

  // Metrics 15s timer (re-runs immediately when service or windowMinutes changes)
  useEffect(() => {
    mountedRef.current = true;
    if (!enabled) return undefined;

    fetchMetrics({ force: true, svc: service, win: windowMinutes });
    const metTimer = setInterval(() => fetchMetrics({ svc: service, win: windowMinutes }), METRICS_INTERVAL_MS);

    return () => {
      clearInterval(metTimer);
      if (metricsAbortRef.current) metricsAbortRef.current.abort();
    };
  }, [enabled, service, windowMinutes, fetchMetrics]);

  useEffect(() => {
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const refreshAll = useCallback(() => {
    fetchSummaryAndActivity({ force: true });
    fetchMetrics({ force: true, svc: service, win: windowMinutes });
  }, [fetchSummaryAndActivity, fetchMetrics, service, windowMinutes]);

  return {
    summary,
    activity,
    metrics,
    metricsLoading,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
