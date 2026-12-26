import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe polling hook for Module 06 — Evidence Explorer.
 *
 * - List + summary refresh every 10s (pauses when hidden, refreshes on focus, halts on 401).
 * - Unified timeline + recovery verification refresh every 20s.
 * - Never triggers RCA, diagnostic probes, or evidence writes automatically.
 */
export function useEvidenceData({ enabled = false, filters = {}, timelineIncidentId = null }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState(null);
  const [timeline, setTimeline] = useState([]);
  const [recovery, setRecovery] = useState([]);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const listAbortRef = useRef(null);
  const extraAbortRef = useRef(null);
  const haltedRef = useRef(false);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;
  const incRef = useRef(timelineIncidentId);
  incRef.current = timelineIncidentId;

  const fetchListAndSummary = useCallback(async () => {
    if (haltedRef.current) return;
    if (listAbortRef.current) listAbortRef.current.abort();
    const ctrl = new AbortController();
    listAbortRef.current = ctrl;
    try {
      const [listRes, sumRes] = await Promise.all([
        api.evidenceFiltered(filtersRef.current, { signal: ctrl.signal }),
        api.evidenceSummary(filtersRef.current, { signal: ctrl.signal }),
      ]);
      if (ctrl.signal.aborted) return;
      const rows = Array.isArray(listRes?.items) ? listRes.items : [];
      setItems(rows);
      setTotal(typeof listRes?.total === 'number' ? listRes.total : rows.length);
      setSummary(sumRes);
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (e) {
      if (e.name === 'AbortError') return;
      if (e.status === 401) {
        haltedRef.current = true;
        return;
      }
      setBackendUnavailable(true);
    }
  }, []);

  const fetchTimelineAndRecovery = useCallback(async () => {
    if (haltedRef.current) return;
    if (extraAbortRef.current) extraAbortRef.current.abort();
    const ctrl = new AbortController();
    extraAbortRef.current = ctrl;
    try {
      const [tlRes, recRes] = await Promise.all([
        api.evidenceTimeline(incRef.current, 60, { signal: ctrl.signal }),
        api.evidenceRecoveryVerification(incRef.current, 30, { signal: ctrl.signal }),
      ]);
      if (ctrl.signal.aborted) return;
      setTimeline(Array.isArray(tlRes?.events) ? tlRes.events : []);
      setRecovery(Array.isArray(recRes?.items) ? recRes.items : []);
    } catch (e) {
      if (e.name === 'AbortError') return;
      if (e.status === 401) haltedRef.current = true;
    }
  }, []);

  const refreshAll = useCallback(() => {
    haltedRef.current = false;
    fetchListAndSummary();
    fetchTimelineAndRecovery();
  }, [fetchListAndSummary, fetchTimelineAndRecovery]);

  const filterKey = JSON.stringify(filters);
  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchListAndSummary();
    return undefined;
  }, [enabled, filterKey, fetchListAndSummary]);

  useEffect(() => {
    if (!enabled) return undefined;
    fetchTimelineAndRecovery();
    return undefined;
  }, [enabled, timelineIncidentId, fetchTimelineAndRecovery]);

  useEffect(() => {
    if (!enabled) return undefined;
    const t1 = setInterval(() => {
      if (document.visibilityState === 'visible') fetchListAndSummary();
    }, 10000);
    const t2 = setInterval(() => {
      if (document.visibilityState === 'visible') fetchTimelineAndRecovery();
    }, 20000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') refreshAll();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(t1);
      clearInterval(t2);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (listAbortRef.current) listAbortRef.current.abort();
      if (extraAbortRef.current) extraAbortRef.current.abort();
    };
  }, [enabled, fetchListAndSummary, fetchTimelineAndRecovery, refreshAll]);

  return {
    items,
    total,
    summary,
    timeline,
    recovery,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
