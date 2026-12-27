import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only polling hook for Module 09 — Recommendations.
 *
 * - Loads allowlisted action metadata & incident selector once on entering the page.
 * - Polls persisted recommendations + approvals status every 15s (pauses when hidden,
 *   halts on 401, cleans up AbortControllers on unmount).
 * - Immediately clears stale incident summary on incident switch.
 * - NEVER auto-generates recommendations, approves requests, or simulates recovery.
 */
export function useRecommendationsData({ enabled = false, selectedIncidentId = null, operationalOnly = true }) {
  const [recommendations, setRecommendations] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [actions, setActions] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [incidentContext, setIncidentContext] = useState(null);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const initAbortRef = useRef(null);
  const pollAbortRef = useRef(null);
  const ctxAbortRef = useRef(null);
  const ctxSeqRef = useRef(0);
  const haltedRef = useRef(false);
  const incRef = useRef(selectedIncidentId);
  incRef.current = selectedIncidentId;
  const opOnlyRef = useRef(operationalOnly);
  opOnlyRef.current = operationalOnly;

  const fetchInit = useCallback(async () => {
    if (haltedRef.current) return;
    if (initAbortRef.current) initAbortRef.current.abort();
    const ctrl = new AbortController();
    initAbortRef.current = ctrl;
    try {
      const [acts, incs] = await Promise.all([
        api.remediationActions({ signal: ctrl.signal }),
        api.rcaIncidents({ limit: 50, offset: 0, operational_only: opOnlyRef.current }, { signal: ctrl.signal }),
      ]);
      if (ctrl.signal.aborted) return;
      setActions(Array.isArray(acts) ? acts : []);
      setIncidents(Array.isArray(incs?.items) ? incs.items : []);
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
      const [recs, aprs] = await Promise.all([
        api.recommendations(200, reqOpts),
        api.approvals(200, reqOpts).catch(() => []),
      ]);
      if (ctrl.signal.aborted) return;
      setRecommendations(Array.isArray(recs) ? recs : []);
      setApprovals(Array.isArray(aprs) ? aprs : []);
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

  const fetchContext = useCallback(async (incId) => {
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
    fetchInit();
    fetchLive();
    if (incRef.current) fetchContext(incRef.current);
  }, [fetchInit, fetchLive, fetchContext]);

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
      if (ctxAbortRef.current) ctxAbortRef.current.abort();
    };
  }, [enabled, operationalOnly, fetchInit, fetchLive]);

  useEffect(() => {
    if (!enabled) return undefined;
    if (!selectedIncidentId) {
      setIncidentContext(null);
      return undefined;
    }
    setIncidentContext((prev) => (
      Number(prev?.incident?.incident_id) === Number(selectedIncidentId) ? prev : null
    ));
    fetchContext(selectedIncidentId);
    return undefined;
  }, [enabled, selectedIncidentId, fetchContext]);

  return {
    recommendations,
    approvals,
    actions,
    incidents,
    incidentContext,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
