import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

const BASE_POLL_MS = 3000;
const MAX_BACKOFF_MS = 30000;
const MAX_NOTIFICATIONS = 5;

function buildNotification(evt) {
  const name = evt.display_name || evt.service_name;
  const isDown = evt.new_status === 'DOWN';
  const isRecovering = evt.new_status === 'RECOVERING';
  const isRecovered = evt.new_status === 'UP' && (evt.previous_status === 'DOWN' || evt.previous_status === 'RECOVERING');

  if (!isDown && !isRecovering && !isRecovered) return null;

  let title = '';
  let tone = 'info';
  if (isDown) {
    title = `${name} is unavailable. Service health checks failed.`;
    tone = 'down';
  } else if (isRecovered) {
    title = `${name} is healthy again.`;
    tone = 'up';
  } else {
    title = `${name} is recovering. Verifying stability...`;
    tone = 'recovering';
  }

  return {
    id: `${evt.event_id}:${evt.service_name}:${evt.new_status}`,
    event_id: evt.event_id,
    tone,
    title,
    service_name: evt.service_name,
    display_name: name,
    observed_at: evt.observed_at,
    last_success_at: evt.last_success_at,
    health_reason: evt.health_reason,
    health_source: evt.health_source,
    observed_downtime_sec: evt.observed_downtime_sec,
    incident_id: evt.incident_id,
    incident_key: evt.incident_key,
  };
}

/**
 * Shared lightweight live health polling hook.
 * - One timer for the entire dashboard.
 * - Zero overlapping requests; cancels obsolete requests on unmount.
 * - Pauses when the tab is hidden; refreshes immediately on focus/visibility.
 * - Halts cleanly on 401; applies bounded exponential backoff on transient failures.
 * - Deduplicates live failure/recovery notifications (seeded on first load so history doesn't spam).
 */
export function useLiveHealth({ enabled = true, intervalMs = BASE_POLL_MS, pollFn = api.servicesHealthLive } = {}) {
  const [snapshot, setSnapshot] = useState(null);
  const [connectionState, setConnectionState] = useState('idle'); // idle | live | stale | disconnected | auth_expired
  const [lastUpdated, setLastUpdated] = useState(null);
  const [notifications, setNotifications] = useState([]);

  const timerRef = useRef(null);
  const abortRef = useRef(null);
  const inFlightRef = useRef(false);
  const stoppedRef = useRef(false);
  const backoffRef = useRef(intervalMs);
  const mountedRef = useRef(true);
  const seededEventsRef = useRef(false);
  const seenEventIdsRef = useRef(new Set());
  const pollFnRef = useRef(pollFn);
  pollFnRef.current = pollFn;

  const dismissNotification = useCallback((id) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const clearTimer = useCallback(() => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const fetchOnce = useCallback(async ({ force = false } = {}) => {
    if (stoppedRef.current || !mountedRef.current) return;
    if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    if (inFlightRef.current) return;

    inFlightRef.current = true;
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      const data = await pollFnRef.current({ signal: ctrl.signal });
      if (!mountedRef.current || ctrl.signal.aborted) return;

      setSnapshot(data);
      setLastUpdated(data?.snapshot_at || new Date().toISOString());
      setConnectionState(data?.prometheus_available === false ? 'stale' : 'live');
      backoffRef.current = intervalMs;

      const transitions = Array.isArray(data?.recent_transitions) ? data.recent_transitions : [];
      if (!seededEventsRef.current) {
        // Seed existing historical transition IDs so page load doesn't fire fake popups
        transitions.forEach((e) => {
          if (e?.event_id != null) seenEventIdsRef.current.add(e.event_id);
        });
        seededEventsRef.current = true;
      } else {
        const freshNotes = [];
        // Process oldest -> newest so notifications appear in chronological order
        [...transitions].reverse().forEach((e) => {
          if (e?.event_id == null || seenEventIdsRef.current.has(e.event_id)) return;
          seenEventIdsRef.current.add(e.event_id);
          const note = buildNotification(e);
          if (note) freshNotes.push(note);
        });
        if (freshNotes.length > 0) {
          setNotifications((prev) => {
            const existingIds = new Set(prev.map((n) => n.id));
            const merged = [...freshNotes.filter((n) => !existingIds.has(n.id)).reverse(), ...prev];
            return merged.slice(0, MAX_NOTIFICATIONS);
          });
        }
      }
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      if (err?.status === 401) {
        stoppedRef.current = true;
        setConnectionState('auth_expired');
        clearTimer();
        return;
      }
      backoffRef.current = Math.min(MAX_BACKOFF_MS, Math.max(intervalMs, backoffRef.current * 2));
      setConnectionState('disconnected');
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null;
      inFlightRef.current = false;
    }
  }, [intervalMs, clearTimer]);

  const scheduleNext = useCallback(() => {
    clearTimer();
    if (!enabled || stoppedRef.current || !mountedRef.current) return;
    timerRef.current = setTimeout(async () => {
      await fetchOnce();
      scheduleNext();
    }, backoffRef.current);
  }, [enabled, fetchOnce, clearTimer]);

  useEffect(() => {
    mountedRef.current = true;
    stoppedRef.current = false;
    backoffRef.current = intervalMs;

    if (!enabled) {
      clearTimer();
      if (abortRef.current) abortRef.current.abort();
      return undefined;
    }

    (async () => {
      await fetchOnce({ force: true });
      scheduleNext();
    })();

    const onVisibility = () => {
      if (typeof document !== 'undefined' && document.visibilityState === 'visible' && !stoppedRef.current) {
        backoffRef.current = intervalMs;
        fetchOnce({ force: true }).then(() => scheduleNext());
      }
    };
    const onFocus = () => {
      if (!stoppedRef.current) {
        backoffRef.current = intervalMs;
        fetchOnce({ force: true }).then(() => scheduleNext());
      }
    };

    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onVisibility);
    if (typeof window !== 'undefined') window.addEventListener('focus', onFocus);

    return () => {
      mountedRef.current = false;
      clearTimer();
      if (abortRef.current) abortRef.current.abort();
      if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onVisibility);
      if (typeof window !== 'undefined') window.removeEventListener('focus', onFocus);
    };
  }, [enabled, intervalMs, fetchOnce, scheduleNext, clearTimer]);

  return {
    snapshot,
    connectionState,
    lastUpdated,
    notifications,
    dismissNotification,
    refreshNow: () => fetchOnce({ force: true }),
  };
}
