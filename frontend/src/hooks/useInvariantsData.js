import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only polling hook for Module 08 — Behavioral Validation.
 *
 * - Fetches rule definitions & scheduler status once on entering the page.
 * - Polls summary, recent evaluations, and recent confirmed violations every 15s
 *   (pauses when tab is hidden, halts on 401, cleans up AbortControllers on unmount).
 * - NEVER triggers POST /invariants/evaluate-all or POST /invariants/{id}/evaluate automatically.
 */
export function useInvariantsData({ enabled = false, operationalOnly = true }) {
  const [invariants, setInvariants] = useState([]);
  const [summary, setSummary] = useState(null);
  const [evaluations, setEvaluations] = useState([]);
  const [violations, setViolations] = useState([]);
  const [schedulerStatus, setSchedulerStatus] = useState(null);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const initAbortRef = useRef(null);
  const pollAbortRef = useRef(null);
  const haltedRef = useRef(false);
  const opOnlyRef = useRef(operationalOnly);
  opOnlyRef.current = operationalOnly;

  const fetchInit = useCallback(async () => {
    if (haltedRef.current) return;
    if (initAbortRef.current) initAbortRef.current.abort();
    const ctrl = new AbortController();
    initAbortRef.current = ctrl;
    try {
      const [defs, sched] = await Promise.all([
        api.invariants({ signal: ctrl.signal }),
        api.invariantSchedulerStatus({ signal: ctrl.signal }).catch(() => null),
      ]);
      if (ctrl.signal.aborted) return;
      setInvariants(Array.isArray(defs) ? defs : []);
      setSchedulerStatus(sched);
    } catch (e) {
      if (e.name === 'AbortError') return;
      if (e.status === 401) {
        haltedRef.current = true;
        return;
      }
      setBackendUnavailable(true);
    }
  }, []);

  const fetchLive = useCallback(async () => {
    if (haltedRef.current) return;
    if (pollAbortRef.current) pollAbortRef.current.abort();
    const ctrl = new AbortController();
    pollAbortRef.current = ctrl;
    try {
      const reqOpts = { signal: ctrl.signal, operational_only: opOnlyRef.current };
      const [sum, evals, viols] = await Promise.all([
        api.invariantsSummary(reqOpts),
        api.invariantEvaluations(50, reqOpts),
        api.invariantViolations(5, reqOpts).catch(() => []),
      ]);
      if (ctrl.signal.aborted) return;
      setSummary(sum);
      setEvaluations(Array.isArray(evals) ? evals : []);
      setViolations(Array.isArray(viols) ? viols : []);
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

  const refreshAll = useCallback(() => {
    haltedRef.current = false;
    fetchInit();
    fetchLive();
  }, [fetchInit, fetchLive]);

  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchInit();
    fetchLive();
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchLive();
    }, 15000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') fetchLive();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (initAbortRef.current) initAbortRef.current.abort();
      if (pollAbortRef.current) pollAbortRef.current.abort();
    };
  }, [enabled, operationalOnly, fetchInit, fetchLive]);

  return {
    invariants,
    summary,
    evaluations,
    violations,
    schedulerStatus,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
