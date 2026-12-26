import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe polling hook for Module 05 — Root-Cause Analysis.
 *
 * - Polls global summary + incident selector every 10s (never triggers POST /rca/analyze!).
 * - Fetches full incident investigation context whenever selectedIncidentId changes
 *   using AbortController + sequence token so rapid incident switches never overwrite
 *   the active incident with a stale response.
 * - Pauses when tab is hidden, refreshes immediately on focus, halts on 401.
 */
export function useRcaData({ enabled = false, filters = {}, selectedIncidentId = null, onAutoSelect = null }) {
  const [summary, setSummary] = useState(null);
  const [incidents, setIncidents] = useState([]);
  const [incidentsTotal, setIncidentsTotal] = useState(0);
  const [context, setContext] = useState(null);
  const [contextLoading, setContextLoading] = useState(false);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const summaryAbortRef = useRef(null);
  const contextAbortRef = useRef(null);
  const contextSeqRef = useRef(0);
  const haltedRef = useRef(false);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;
  const onAutoSelectRef = useRef(onAutoSelect);
  onAutoSelectRef.current = onAutoSelect;
  const selectedIdRef = useRef(selectedIncidentId);
  selectedIdRef.current = selectedIncidentId;

  const fetchSummaryAndList = useCallback(async () => {
    if (haltedRef.current) return;
    if (summaryAbortRef.current) summaryAbortRef.current.abort();
    const ctrl = new AbortController();
    summaryAbortRef.current = ctrl;
    try {
      const [sum, list] = await Promise.all([
        api.rcaSummary({ signal: ctrl.signal }),
        api.rcaIncidents(filtersRef.current, { signal: ctrl.signal }),
      ]);
      if (ctrl.signal.aborted) return;
      setSummary(sum);
      const items = Array.isArray(list?.items) ? list.items : [];
      setIncidents(items);
      setIncidentsTotal(typeof list?.total === 'number' ? list.total : items.length);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
      if (!selectedIdRef.current && items[0]?.incident_id && onAutoSelectRef.current) {
        onAutoSelectRef.current(items[0].incident_id);
      }
    } catch (e) {
      if (e.name === 'AbortError') return;
      if (e.status === 401) {
        haltedRef.current = true;
        return;
      }
      setBackendUnavailable(true);
    }
  }, []);

  const fetchContext = useCallback(async (incId) => {
    if (!incId || haltedRef.current) return;
    if (contextAbortRef.current) contextAbortRef.current.abort();
    const ctrl = new AbortController();
    contextAbortRef.current = ctrl;
    const seq = ++contextSeqRef.current;
    setContextLoading(true);
    try {
      const ctx = await api.rcaIncidentContext(incId, { signal: ctrl.signal });
      if (ctrl.signal.aborted || seq !== contextSeqRef.current) return;
      setContext(ctx);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (e) {
      if (e.name === 'AbortError' || seq !== contextSeqRef.current) return;
      if (e.status === 401) {
        haltedRef.current = true;
        return;
      }
      if (e.status === 404) {
        setContext(null);
      } else {
        setBackendUnavailable(true);
      }
    } finally {
      if (seq === contextSeqRef.current) setContextLoading(false);
    }
  }, []);

  const refreshAll = useCallback(() => {
    haltedRef.current = false;
    fetchSummaryAndList();
    if (selectedIdRef.current) fetchContext(selectedIdRef.current);
  }, [fetchSummaryAndList, fetchContext]);

  // Refetch incident selector immediately whenever filters change
  const filterKey = JSON.stringify(filters);
  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchSummaryAndList();
    return undefined;
  }, [enabled, filterKey, fetchSummaryAndList]);

  // Refetch incident context immediately when selectedIncidentId changes
  useEffect(() => {
    if (!enabled || !selectedIncidentId) return undefined;
    fetchContext(selectedIncidentId);
    return undefined;
  }, [enabled, selectedIncidentId, fetchContext]);

  // 10s read-only polling + focus refresh + unmount cleanup
  useEffect(() => {
    if (!enabled) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchSummaryAndList();
    }, 10000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') {
        fetchSummaryAndList();
        if (selectedIdRef.current) fetchContext(selectedIdRef.current);
      }
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (summaryAbortRef.current) summaryAbortRef.current.abort();
      if (contextAbortRef.current) contextAbortRef.current.abort();
    };
  }, [enabled, fetchSummaryAndList, fetchContext]);

  return {
    summary,
    incidents,
    incidentsTotal,
    context,
    contextLoading,
    backendUnavailable,
    lastUpdated,
    refreshAll,
    refreshContext: () => selectedIdRef.current && fetchContext(selectedIdRef.current),
  };
}
