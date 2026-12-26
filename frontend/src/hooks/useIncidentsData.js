import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

const LIST_INTERVAL_MS = 5000;
const SUMMARY_INTERVAL_MS = 5000;

/**
 * Lightweight tiered polling hook for Module 03 Incident Monitoring.
 * - List: 5s (paginated, filtered, sorted)
 * - Summary / Charts: 15s (full-dataset SQL aggregates)
 * - Cancels obsolete requests on filter change/unmount, pauses on hidden tab, halts on 401.
 */
export function useIncidentsData({
  enabled = true,
  filters = {},
} = {}) {
  const [listData, setListData] = useState({ items: [], total: 0, limit: 25, offset: 0 });
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const listAbortRef = useRef(null);
  const sumAbortRef = useRef(null);
  const authStoppedRef = useRef(false);
  const mountedRef = useRef(true);
  const listSeqRef = useRef(0);
  const sumSeqRef = useRef(0);

  const filtersKey = JSON.stringify(filters);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;

  const fetchList = useCallback(async ({ force = false } = {}) => {
    if (!enabled || authStoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (listAbortRef.current) listAbortRef.current.abort();
    const ctrl = new AbortController();
    listAbortRef.current = ctrl;
    const seq = ++listSeqRef.current;
    if (force) setLoading(true);
    try {
      const res = await api.incidentsFiltered(filtersRef.current, { signal: ctrl.signal });
      if (!mountedRef.current || ctrl.signal.aborted || seq !== listSeqRef.current) return;
      setListData(res);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) {
        authStoppedRef.current = true;
        return;
      }
      if (!err?.status || err.status >= 500) setBackendUnavailable(true);
    } finally {
      if (listAbortRef.current === ctrl) listAbortRef.current = null;
      if (seq === listSeqRef.current) setLoading(false);
    }
  }, [enabled]);

  const fetchSummary = useCallback(async ({ force = false } = {}) => {
    if (!enabled || authStoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (sumAbortRef.current) sumAbortRef.current.abort();
    const ctrl = new AbortController();
    sumAbortRef.current = ctrl;
    const seq = ++sumSeqRef.current;
    try {
      const { limit, offset, sort_by, sort_dir, ...sumParams } = filtersRef.current;
      const res = await api.incidentsSummary(sumParams, { signal: ctrl.signal });
      if (!mountedRef.current || ctrl.signal.aborted || seq !== sumSeqRef.current) return;
      setSummary(res);
      setBackendUnavailable(false);
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) {
        authStoppedRef.current = true;
        return;
      }
      if (!err?.status || err.status >= 500) setBackendUnavailable(true);
    } finally {
      if (sumAbortRef.current === ctrl) sumAbortRef.current = null;
    }
  }, [enabled]);

  useEffect(() => {
    if (enabled) authStoppedRef.current = false;
  }, [enabled]);

  useEffect(() => {
    mountedRef.current = true;
    if (!enabled) return undefined;
    fetchList({ force: true });
    fetchSummary({ force: true });

    const listTimer = setInterval(() => fetchList(), LIST_INTERVAL_MS);
    const sumTimer = setInterval(() => fetchSummary(), SUMMARY_INTERVAL_MS);
    const onWake = () => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        fetchList({ force: true });
        fetchSummary({ force: true });
      }
    };
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onWake);
    if (typeof window !== 'undefined') window.addEventListener('focus', onWake);

    return () => {
      clearInterval(listTimer);
      clearInterval(sumTimer);
      if (listAbortRef.current) listAbortRef.current.abort();
      if (sumAbortRef.current) sumAbortRef.current.abort();
      if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onWake);
      if (typeof window !== 'undefined') window.removeEventListener('focus', onWake);
    };
  }, [enabled, filtersKey, fetchList, fetchSummary]);

  useEffect(() => () => { mountedRef.current = false; }, []);

  const refreshAll = useCallback(() => {
    fetchList({ force: true });
    fetchSummary({ force: true });
  }, [fetchList, fetchSummary]);

  return {
    items: listData.items || [],
    total: listData.total ?? 0,
    summary,
    loading,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
