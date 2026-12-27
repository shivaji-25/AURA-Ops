import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only hook for Module 07 — Active Diagnostics.
 *
 * - Loads probe registry & incident selector once on entering the page (zero polling).
 * - Immediately clears stale diagnostic state on incident switch so results from a
 *   previous incident never flash under the new incident ID.
 * - Handles missing RCA (HTTP 404 from /uncertainty or /utilities) cleanly via missingRca=true.
 * - NEVER triggers POST /diagnostics/incidents/{id}/run on load, refresh, or polling.
 */
export function useDiagnosticsData({ enabled = false, selectedIncidentId = null, onAutoSelect = null }) {
  const [probes, setProbes] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [uncertainty, setUncertainty] = useState(null);
  const [utilities, setUtilities] = useState(null);
  const [history, setHistory] = useState([]);
  const [sessionDetail, setSessionDetail] = useState(null);
  const [missingRca, setMissingRca] = useState(false);
  const [loading, setLoading] = useState(false);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const initAbortRef = useRef(null);
  const incAbortRef = useRef(null);
  const seqRef = useRef(0);
  const haltedRef = useRef(false);
  const onAutoSelectRef = useRef(onAutoSelect);
  onAutoSelectRef.current = onAutoSelect;
  const selectedIdRef = useRef(selectedIncidentId);
  selectedIdRef.current = selectedIncidentId;

  const fetchInitial = useCallback(async () => {
    if (haltedRef.current) return;
    if (initAbortRef.current) initAbortRef.current.abort();
    const ctrl = new AbortController();
    initAbortRef.current = ctrl;
    try {
      const [probeRes, incRes] = await Promise.all([
        api.probes({ signal: ctrl.signal }),
        api.rcaIncidents({ limit: 50, offset: 0 }, { signal: ctrl.signal }),
      ]);
      if (ctrl.signal.aborted) return;
      setProbes(Array.isArray(probeRes?.probes) ? probeRes.probes : []);
      const items = Array.isArray(incRes?.items) ? incRes.items : [];
      setIncidents(items);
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

  const fetchIncidentDiagnostics = useCallback(async (incId) => {
    if (!incId || haltedRef.current) return;
    if (incAbortRef.current) incAbortRef.current.abort();
    const ctrl = new AbortController();
    incAbortRef.current = ctrl;
    const seq = ++seqRef.current;
    setLoading(true);
    try {
      const [histRes, uncRes, utilRes] = await Promise.all([
        api.diagnosticHistory(incId, { signal: ctrl.signal }).catch((e) => {
          if (e.name === 'AbortError' || e.status === 401) throw e;
          return [];
        }),
        api.diagnosticUncertainty(incId, { signal: ctrl.signal }).catch((e) => {
          if (e.name === 'AbortError' || e.status === 401) throw e;
          if (e.status === 404) return { __notFound: true };
          throw e;
        }),
        api.diagnosticUtilities(incId, { signal: ctrl.signal }).catch((e) => {
          if (e.name === 'AbortError' || e.status === 401) throw e;
          if (e.status === 404) return { __notFound: true };
          throw e;
        }),
      ]);
      if (ctrl.signal.aborted || seq !== seqRef.current) return;

      const histList = Array.isArray(histRes) ? histRes : [];
      setHistory(histList);

      const noRca = Boolean(uncRes?.__notFound || utilRes?.__notFound);
      setMissingRca(noRca);
      setUncertainty(uncRes?.__notFound ? null : uncRes);
      setUtilities(utilRes?.__notFound ? null : utilRes);

      if (histList[0]?.session_id) {
        const detail = await api.diagnosticSession(histList[0].session_id, { signal: ctrl.signal }).catch(() => null);
        if (ctrl.signal.aborted || seq !== seqRef.current) return;
        setSessionDetail(detail);
      } else {
        setSessionDetail(null);
      }
      setBackendUnavailable(false);
      setLastUpdated(new Date().toISOString());
    } catch (e) {
      if (e.name === 'AbortError' || seq !== seqRef.current) return;
      if (e.status === 401) {
        haltedRef.current = true;
        return;
      }
      setBackendUnavailable(true);
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, []);

  const loadSession = useCallback(async (sessionId) => {
    if (!sessionId) return;
    try {
      const detail = await api.diagnosticSession(sessionId);
      setSessionDetail(detail);
    } catch {
      // keep existing session view on error
    }
  }, []);

  const refreshAll = useCallback(() => {
    haltedRef.current = false;
    fetchInitial();
    if (selectedIdRef.current) fetchIncidentDiagnostics(selectedIdRef.current);
  }, [fetchInitial, fetchIncidentDiagnostics]);

  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchInitial();
    return () => {
      if (initAbortRef.current) initAbortRef.current.abort();
      if (incAbortRef.current) incAbortRef.current.abort();
    };
  }, [enabled, fetchInitial]);

  useEffect(() => {
    if (!enabled) return undefined;
    setUncertainty(null);
    setUtilities(null);
    setHistory([]);
    setSessionDetail(null);
    setMissingRca(false);
    if (!selectedIncidentId) return undefined;
    fetchIncidentDiagnostics(selectedIncidentId);
    return undefined;
  }, [enabled, selectedIncidentId, fetchIncidentDiagnostics]);

  return {
    probes,
    incidents,
    uncertainty,
    utilities,
    history,
    sessionDetail,
    missingRca,
    loading,
    backendUnavailable,
    lastUpdated,
    refreshAll,
    loadSession,
  };
}
