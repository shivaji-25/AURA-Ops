import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

const LIST_INTERVAL_MS = 5000;
const TIMELINE_INTERVAL_MS = 10000;
const MODEL_INTERVAL_MS = 30000;

/**
 * Tiered polling hook for Module 04 Anomaly Timeline.
 * - List & Analytics: 5s
 * - Timeline chart: 10s
 * - Model / Scheduler status: 30s
 * NEVER calls POST /detection/run or POST /detection/train automatically.
 */
export function useAnomaliesData({
  enabled = true,
  filters = {},
  timelineService = 'api-gateway',
  timelineMetric = 'http_latency_p95',
  timelineWindow = 60,
} = {}) {
  const [listData, setListData] = useState({ items: [], total: 0, limit: 25, offset: 0 });
  const [analytics, setAnalytics] = useState(null);
  const [timeline, setTimeline] = useState(null);
  const [models, setModels] = useState([]);
  const [detStatus, setDetStatus] = useState(null);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const listAbortRef = useRef(null);
  const tlAbortRef = useRef(null);
  const metaAbortRef = useRef(null);
  const authStoppedRef = useRef(false);
  const mountedRef = useRef(true);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;
  const filtersKey = JSON.stringify(filters);

  const fetchListAndAnalytics = useCallback(async ({ force = false } = {}) => {
    if (!enabled || authStoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (listAbortRef.current) listAbortRef.current.abort();
    const ctrl = new AbortController();
    listAbortRef.current = ctrl;
    try {
      const { limit, offset, sort_by, sort_dir, ...sumParams } = filtersRef.current;
      const [lst, an] = await Promise.all([
        api.anomaliesFiltered(filtersRef.current, { signal: ctrl.signal }),
        api.anomaliesAnalytics(sumParams, { signal: ctrl.signal }),
      ]);
      if (!mountedRef.current || ctrl.signal.aborted) return;
      setListData(lst);
      setAnalytics(an);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) { authStoppedRef.current = true; return; }
      if (!err?.status || err.status >= 500) setBackendUnavailable(true);
    } finally {
      if (listAbortRef.current === ctrl) listAbortRef.current = null;
    }
  }, [enabled]);

  const fetchTimeline = useCallback(async ({ force = false } = {}) => {
    if (!enabled || authStoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (tlAbortRef.current) tlAbortRef.current.abort();
    const ctrl = new AbortController();
    tlAbortRef.current = ctrl;
    try {
      const res = await api.anomalyTimeline(timelineService, timelineMetric, timelineWindow, { signal: ctrl.signal });
      if (!mountedRef.current || ctrl.signal.aborted) return;
      setTimeline(res);
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) { authStoppedRef.current = true; return; }
    } finally {
      if (tlAbortRef.current === ctrl) tlAbortRef.current = null;
    }
  }, [enabled, timelineService, timelineMetric, timelineWindow]);

  const fetchMeta = useCallback(async ({ force = false } = {}) => {
    if (!enabled || authStoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (metaAbortRef.current) metaAbortRef.current.abort();
    const ctrl = new AbortController();
    metaAbortRef.current = ctrl;
    try {
      const [m, st] = await Promise.all([
        api.detectionModels({ signal: ctrl.signal }),
        api.detectionStatus({ signal: ctrl.signal }),
      ]);
      if (!mountedRef.current || ctrl.signal.aborted) return;
      setModels(m?.models || []);
      setDetStatus(st);
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) { authStoppedRef.current = true; return; }
    } finally {
      if (metaAbortRef.current === ctrl) metaAbortRef.current = null;
    }
  }, [enabled]);

  useEffect(() => { if (enabled) authStoppedRef.current = false; }, [enabled]);

  useEffect(() => {
    mountedRef.current = true;
    if (!enabled) return undefined;
    fetchListAndAnalytics({ force: true });
    const t = setInterval(() => fetchListAndAnalytics(), LIST_INTERVAL_MS);
    const onWake = () => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        fetchListAndAnalytics({ force: true });
        fetchTimeline({ force: true });
      }
    };
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onWake);
    if (typeof window !== 'undefined') window.addEventListener('focus', onWake);
    return () => {
      clearInterval(t);
      if (listAbortRef.current) listAbortRef.current.abort();
      if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onWake);
      if (typeof window !== 'undefined') window.removeEventListener('focus', onWake);
    };
  }, [enabled, filtersKey, fetchListAndAnalytics, fetchTimeline]);

  useEffect(() => {
    if (!enabled) return undefined;
    fetchTimeline({ force: true });
    const t = setInterval(() => fetchTimeline(), TIMELINE_INTERVAL_MS);
    return () => { clearInterval(t); if (tlAbortRef.current) tlAbortRef.current.abort(); };
  }, [enabled, fetchTimeline]);

  useEffect(() => {
    if (!enabled) return undefined;
    fetchMeta({ force: true });
    const t = setInterval(() => fetchMeta(), MODEL_INTERVAL_MS);
    return () => { clearInterval(t); if (metaAbortRef.current) metaAbortRef.current.abort(); };
  }, [enabled, fetchMeta]);

  useEffect(() => () => { mountedRef.current = false; }, []);

  const refreshAll = useCallback(() => {
    fetchListAndAnalytics({ force: true });
    fetchTimeline({ force: true });
    fetchMeta({ force: true });
  }, [fetchListAndAnalytics, fetchTimeline, fetchMeta]);

  return {
    items: listData.items || [],
    total: listData.total ?? 0,
    analytics,
    timeline,
    models,
    detStatus,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
