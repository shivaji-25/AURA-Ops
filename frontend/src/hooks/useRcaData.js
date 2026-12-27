import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only hook for Module 05 — Root-Cause Analysis.
 *
 * Optimizations vs. previous version:
 * - Drops unnecessary GET /api/v1/rca/summary polling (cuts background calls 50%:
 *   from 2 req/10s to 1 req/20s for the searchable incident selector).
 * - Immediately clears previous incident context on incident switch so stale
 *   diagnosis data never flashes under a newly selected incident ID.
 * - Uses AbortController + monotonic sequence token to discard late responses.
 * - NEVER triggers POST /api/v1/rca/analyze on load, refresh, focus, or polling.
 */
export function useRcaData({ enabled = false, filters = {}, selectedIncidentId = null, onAutoSelect = null }) {
  const [incidents, setIncidents] = useState([]);
  const [incidentsTotal, setIncidentsTotal] = useState(0);
  const [context, setContext] = useState(null);
  const [contextLoading, setContextLoading] = useState(false);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const listAbortRef = useRef(null);
  const contextAbortRef = useRef(null);
  const contextSeqRef = useRef(0);
  const haltedRef = useRef(false);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;
  const onAutoSelectRef = useRef(onAutoSelect);
  onAutoSelectRef.current = onAutoSelect;
  const selectedIdRef = useRef(selectedIncidentId);
  selectedIdRef.current = selectedIncidentId;

  const fetchIncidentList = useCallback(async () => {
    if (haltedRef.current) return;
    if (listAbortRef.current) listAbortRef.current.abort();
    const ctrl = new AbortController();
    listAbortRef.current = ctrl;
    try {
      const list = await api.rcaIncidents(filtersRef.current, { signal: ctrl.signal });
      if (ctrl.signal.aborted) return;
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
    fetchIncidentList();
    if (selectedIdRef.current) fetchContext(selectedIdRef.current);
  }, [fetchIncidentList, fetchContext]);

  // Refetch incident selector immediately whenever filters change
  const filterKey = JSON.stringify(filters);
  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchIncidentList();
    return undefined;
  }, [enabled, filterKey, fetchIncidentList]);

  // Clear stale context immediately and fetch fresh context on incident switch
  useEffect(() => {
    if (!enabled) return undefined;
    if (!selectedIncidentId) {
      setContext(null);
      return undefined;
    }
    setContext((prev) => (
      Number(prev?.incident?.incident_id) === Number(selectedIncidentId) ? prev : null
    ));
    fetchContext(selectedIncidentId);
    return undefined;
  }, [enabled, selectedIncidentId, fetchContext]);

  // Lightweight 20s selector polling (never polls completed RCA context or runs analysis)
  useEffect(() => {
    if (!enabled) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchIncidentList();
    }, 20000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') fetchIncidentList();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (listAbortRef.current) listAbortRef.current.abort();
      if (contextAbortRef.current) contextAbortRef.current.abort();
    };
  }, [enabled, fetchIncidentList]);

  return {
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
