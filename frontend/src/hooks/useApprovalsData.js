import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only polling hook for Module 10 — Approval Center.
 *
 * - Polls approvals + linked recommendations every 10s (pauses when hidden, halts on 401,
 *   cleans up AbortControllers on unmount) so every approval row is enriched with real
 *   service, action, risk, blast-radius, and explanation data without calling loadAll().
 * - NEVER auto-approves, auto-rejects, or executes recovery actions.
 */
export function useApprovalsData({ enabled = false, operationalOnly = true }) {
  const [approvals, setApprovals] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const abortRef = useRef(null);
  const haltedRef = useRef(false);
  const opOnlyRef = useRef(operationalOnly);
  opOnlyRef.current = operationalOnly;

  const fetchApprovals = useCallback(async () => {
    if (haltedRef.current) return;
    if (abortRef.current) abortRef.current.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const reqOpts = { signal: ctrl.signal, operational_only: opOnlyRef.current };
      const [aprs, recs] = await Promise.all([
        api.approvals(200, reqOpts),
        api.recommendations(200, reqOpts).catch(() => []),
      ]);
      if (ctrl.signal.aborted) return;
      setApprovals(Array.isArray(aprs) ? aprs : []);
      setRecommendations(Array.isArray(recs) ? recs : []);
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
    fetchApprovals();
  }, [fetchApprovals]);

  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchApprovals();
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchApprovals();
    }, 10000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') fetchApprovals();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (abortRef.current) abortRef.current.abort();
    };
  }, [enabled, operationalOnly, fetchApprovals]);

  return {
    approvals,
    recommendations,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
