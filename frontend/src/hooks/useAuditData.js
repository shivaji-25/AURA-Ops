import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

/**
 * Lightweight, race-safe read-only hook for Module 12 — Audit History.
 *
 * - Polls filtered audit list + full-dataset SQL summary every 15s (pauses when hidden,
 *   halts on 401, cleans up AbortControllers on unmount).
 * - NEVER automatically scans the full SHA-256 hash chain — integrity check is manual ADMIN only.
 * - NEVER triggers edit/delete/rewrite operations.
 */
export function useAuditData({ enabled = false, filters = {} }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState(null);
  const [chainState, setChainState] = useState({ status: 'NOT_CHECKED', result: null, checkedAt: null });
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const abortRef = useRef(null);
  const haltedRef = useRef(false);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;

  const fetchAudit = useCallback(async () => {
    if (haltedRef.current) return;
    if (abortRef.current) abortRef.current.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const [listRes, sumRes] = await Promise.all([
        api.auditFiltered(filtersRef.current, { signal: ctrl.signal }),
        api.auditSummary(filtersRef.current, { signal: ctrl.signal }),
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

  const verifyIntegrity = useCallback(async () => {
    setChainState((prev) => ({ ...prev, status: 'CHECKING' }));
    try {
      const res = await api.verifyAuditChain();
      setChainState({
        status: res?.intact ? 'VERIFIED' : 'INTEGRITY_ISSUE',
        result: res,
        checkedAt: new Date().toISOString(),
      });
    } catch {
      setChainState({ status: 'UNAVAILABLE', result: null, checkedAt: new Date().toISOString() });
    }
  }, []);

  const refreshAll = useCallback(() => {
    haltedRef.current = false;
    fetchAudit();
  }, [fetchAudit]);

  const filterKey = JSON.stringify(filters);
  useEffect(() => {
    if (!enabled) return undefined;
    haltedRef.current = false;
    fetchAudit();
    return undefined;
  }, [enabled, filterKey, fetchAudit]);

  useEffect(() => {
    if (!enabled) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchAudit();
    }, 15000);
    const onFocus = () => {
      if (document.visibilityState === 'visible') fetchAudit();
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
      if (abortRef.current) abortRef.current.abort();
    };
  }, [enabled, fetchAudit]);

  return {
    items,
    total,
    summary,
    chainState,
    backendUnavailable,
    lastUpdated,
    refreshAll,
    verifyIntegrity,
  };
}
