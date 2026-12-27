import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only hook for Module 06 — Evidence Explorer.
 *
 * Optimizations vs. previous version:
 * - Drops unnecessary /evidence/timeline and /evidence/recovery-verification polling
 *   (cuts background calls from 4 requests per cycle down to 2 lightweight calls:
 *   evidenceFiltered + evidenceSummary every 12s).
 * - Immediately clears stale incident summary when switching incidents.
 * - Never triggers RCA, diagnostic probes, or evidence writes automatically.
 */
export function useEvidenceData({ enabled = false, filters = {}, selectedIncidentId = null }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState(null);
  const [incidents, setIncidents] = useState([]);
  const [incidentContext, setIncidentContext] = useState(null);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const listAbortRef = useRef(null);
  const incAbortRef = useRef(null);
  const ctxAbortRef = useRef(null);
  const listSeqRef = useRef(0);
  const ctxSeqRef = useRef(0);
  const haltedRef = useRef(false);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;

  const fetchListAndSummary = useCallback(async () => {
    if (haltedRef.current) return;
    if (listAbortRef.current) listAbortRef.current.abort();
    const ctrl = new AbortController();
    listAbortRef.current = ctrl;
    const seq = ++listSeqRef.current;
    try {
      const [listRes, sumRes] = await Promise.all([
        api.evidenceFiltered(filtersRef.current, { signal: ctrl.signal }),
        api.evidenceSummary(filtersRef.current, { signal: ctrl.signal }),
      ]);
      if (ctrl.signal.aborted || seq !== listSeqRef.current) return;
      const rows = Array.isArray(listRes?.items) ? listRes.items : [];
      setItems(rows);
      setTotal(typeof listRes?.total === 'number' ? listRes.total : rows.length);
      setSummary(sumRes);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (e) {
      if (e.name === 'AbortError' || seq !== listSeqRef.current) return;
      if (e.status === 401) {
        haltedRef.current = true;
        return;
      }
      setBackendUnavailable(true);
    }
  }, []);

  const fetchIncidentSelector = useCallback(async () => {
    if (haltedRef.current) return;
    if (incAbortRef.current) incAbortRef.current.abort();
    const ctrl = new AbortController();
    incAbortRef.current = ctrl;
    try {
      const res = await api.rcaIncidents(
        { limit: 50, offset: 0, operational_only: filtersRef.current?.operational_only !== false },
        { signal: ctrl.signal },
      );
      if (ctrl.signal.aborted) return;
      setIncidents(Array.isArray(res?.items) ? res.items : []);
    } catch (e) {
      if (e.name === 'AbortError') return;
      if (e.status === 401) haltedRef.current = true;
    }
  }, []);

  const fetchIncidentContext = useCallback(async (incId) => {
    if (!incId || haltedRef.current) {
      setIncidentContext(null);
      return;
    }
    if (ctxAbortRef.current) ctxAbortRef.current.abort();
    const ctrl = new AbortController();
    ctxAbortRef.current = ctrl;
    const seq = ++ctxSeqRef.current;
    try {
      const ctx = await api.rcaIncidentContext(incId, { signal: ctrl.signal });
      if (ctrl.signal.aborted || seq !== ctxSeqRef.current) return;
      setIncidentContext(ctx);
    } catch (e) {
      if (e.name === 'AbortError' || seq !== ctxSeqRef.current) return;
      if (e.status === 404) setIncidentContext(null);
    }
  }, []);

  const refreshAll = useCallback(() => {
    haltedRef.current = false;
    fetchListAndSummary();
    if (selectedIncidentId) fetchIncidentContext(selectedIncidentId);
  }, [fetchListAndSummary, fetchIncidentContext, selectedIncidentId]);

  const filterKey = JSON.stringify(filters);
  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchListAndSummary();
    return undefined;
  }, [enabled, filterKey, fetchListAndSummary]);

  // Load incident selector when entering Evidence Explorer or toggling operational_only
  useEffect(() => {
    if (!enabled) return undefined;
    fetchIncidentSelector();
    return undefined;
  }, [enabled, filters.operational_only, fetchIncidentSelector]);

  // Clear stale incident summary immediately when switching incidents
  useEffect(() => {
    if (!enabled) return undefined;
    const activeId = filters.incident_id ? Number(filters.incident_id) : null;
    if (!activeId) {
      setIncidentContext(null);
      return undefined;
    }
    setIncidentContext((prev) => (
      Number(prev?.incident?.incident_id) === activeId ? prev : null
    ));
    fetchIncidentContext(activeId);
    return undefined;
  }, [enabled, filters.incident_id, fetchIncidentContext]);

  useEffect(() => {
    if (!enabled) return undefined;
    const t = setInterval(() => {
      if (document.visibilityState === 'visible') fetchListAndSummary();
    }, 12000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') fetchListAndSummary();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(t);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (listAbortRef.current) listAbortRef.current.abort();
      if (incAbortRef.current) incAbortRef.current.abort();
      if (ctxAbortRef.current) ctxAbortRef.current.abort();
    };
  }, [enabled, fetchListAndSummary]);

  return {
    items,
    total,
    summary,
    incidents,
    incidentContext,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
