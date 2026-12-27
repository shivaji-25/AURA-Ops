import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only hook for Module 11 — Recovery Verification.
 *
 * - Fetches all executions joined with their latest verification in ONE request
 *   (no N+1 per-execution /verification/{id} calls, no loadAll()).
 * - Refreshes every 15s only when visible and halts on 401.
 * - NEVER triggers recovery execution, rollback, or new verification records.
 */
export function useVerificationData({ enabled = false, incidentId = null, operationalOnly = true }) {
  const [records, setRecords] = useState([]);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const abortRef = useRef(null);
  const haltedRef = useRef(false);
  const incRef = useRef(incidentId);
  incRef.current = incidentId;
  const opOnlyRef = useRef(operationalOnly);
  opOnlyRef.current = operationalOnly;

  const fetchRecords = useCallback(async () => {
    if (haltedRef.current) return;
    if (abortRef.current) abortRef.current.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const res = await api.verificationExecutions(incRef.current, {
        signal: ctrl.signal,
        operational_only: opOnlyRef.current,
      });
      if (ctrl.signal.aborted) return;
      setRecords(Array.isArray(res) ? res : []);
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
    fetchRecords();
  }, [fetchRecords]);

  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchRecords();
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchRecords();
    }, 15000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') fetchRecords();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (abortRef.current) abortRef.current.abort();
    };
  }, [enabled, incidentId, operationalOnly, fetchRecords]);

  return {
    records,
    backendUnavailable,
    lastUpdated,
    refreshAll,
  };
}
