import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Bell, Check, ExternalLink, ShieldAlert } from 'lucide-react';
import { api } from '../services/api';
import { Badge } from './Badge';

export function NotificationBell({ user, onNavigateIncident, onOpenApprovals }) {
  const [open, setOpen] = useState(false);
  const [summary, setSummary] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [err, setErr] = useState('');
  const wrapRef = useRef(null);
  const canAck = ['OPERATOR', 'APPROVER', 'ADMIN', 'SYSTEM_AGENT'].includes(user?.role);

  const load = useCallback(async () => {
    try {
      const res = await api.notificationsSummary();
      setSummary(res);
      setErr('');
    } catch (e) {
      setErr(e?.message || 'Alerts unavailable');
    }
  }, []);

  useEffect(() => {
    const pollIfVisible = () => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        load();
      }
    };
    pollIfVisible();
    const t = setInterval(pollIfVisible, 15000);
    const onVis = () => {
      if (document.visibilityState === 'visible') {
        load();
      }
    };
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', onVis);
    }
    return () => {
      clearInterval(t);
      if (typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', onVis);
      }
    };
  }, [load]);

  useEffect(() => {
    if (!open) return undefined;
    const onDoc = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, [open]);

  const ack = async (notificationId) => {
    setBusyId(notificationId);
    try {
      await api.acknowledgeNotification(notificationId);
      await load();
    } catch (e) {
      setErr(e?.message || 'Failed to acknowledge alert');
    } finally {
      setBusyId(null);
    }
  };

  const unread = summary?.unread_count ?? 0;
  const critUnread = summary?.critical_unread ?? 0;
  const pendingApr = summary?.pending_approvals ?? 0;
  const alerts = summary?.latest_alerts || [];
  const totalBadge = unread + (pendingApr > 0 && unread === 0 ? pendingApr : 0);

  return (
    <div ref={wrapRef} style={{ position: 'relative' }}>
      <button
        type="button"
        className="btn btn-sm"
        aria-label={`Incident notifications (${unread} unread)`}
        onClick={() => {
          setOpen((v) => !v);
          if (!open) load();
        }}
        style={{ position: 'relative', display: 'inline-flex', alignItems: 'center', gap: 5 }}
      >
        <Bell size={13} color={critUnread > 0 ? '#f87171' : undefined} />
        {totalBadge > 0 && (
          <span
            style={{
              background: critUnread > 0 ? '#dc2626' : '#d97706',
              color: '#fff',
              borderRadius: 999,
              padding: '0 6px',
              fontSize: 10,
              fontWeight: 700,
              lineHeight: '16px',
            }}
          >
            {totalBadge > 99 ? '99+' : totalBadge}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Notification center"
          className="card"
          style={{
            position: 'absolute',
            right: 0,
            top: 'calc(100% + 8px)',
            width: 390,
            maxHeight: 480,
            overflowY: 'auto',
            zIndex: 60,
            boxShadow: '0 12px 32px rgba(0,0,0,0.45)',
            padding: 12,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <div style={{ fontWeight: 700, fontSize: 13, display: 'flex', alignItems: 'center', gap: 6 }}>
              <ShieldAlert size={14} />
              <span>Incident Alerts</span>
            </div>
            <div className="dim" style={{ fontSize: 11 }}>
              {unread} unread · {pendingApr} pending approvals
            </div>
          </div>

          {summary?.storage_mode === 'MIGRATION_PENDING' && (
            <div className="banner-info" style={{ fontSize: 11, marginBottom: 8, padding: '6px 8px' }}>
              Persistent notification storage awaits approved Alembic migration <code>0009_phase13_notifications</code>. Showing pending approval count only.
            </div>
          )}
          {err && <div className="banner-err" style={{ fontSize: 11, marginBottom: 8 }}>{err}</div>}

          {pendingApr > 0 && (
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 8px', marginBottom: 8, borderRadius: 6, background: 'rgba(245, 158, 11, 0.12)', fontSize: 12 }}>
              <span>{pendingApr} recovery request(s) awaiting approval</span>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setOpen(false);
                  onOpenApprovals?.();
                }}
              >
                Review
              </button>
            </div>
          )}

          {alerts.length === 0 ? (
            <div className="dim" style={{ fontSize: 12, padding: '14px 4px', textAlign: 'center' }}>
              No persistent incident alerts recorded.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {alerts.map((n) => (
                <div
                  key={n.notification_id}
                  style={{
                    border: '1px solid rgba(148,163,184,0.2)',
                    borderLeft: `3px solid ${n.severity === 'CRITICAL' ? '#dc2626' : n.severity === 'HIGH' ? '#ea580c' : '#3b82f6'}`,
                    borderRadius: 6,
                    padding: 8,
                    opacity: n.acknowledged_at ? 0.65 : 1,
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, alignItems: 'center' }}>
                    <Badge value={n.severity} />
                    <span className="dim" style={{ fontSize: 10 }}>{n.service_name}</span>
                  </div>
                  <div style={{ fontWeight: 600, fontSize: 12, marginTop: 4 }}>{n.title}</div>
                  <div className="dim" style={{ fontSize: 11, marginTop: 2 }}>{n.summary_redacted}</div>
                  {(n.suspected_cause || n.recommended_action) && (
                    <div className="dim" style={{ fontSize: 10, marginTop: 4 }}>
                      {n.suspected_cause ? `Cause: ${n.suspected_cause}` : ''}
                      {n.suspected_cause && n.recommended_action ? ' · ' : ''}
                      {n.recommended_action ? `Next: ${n.recommended_action}` : ''}
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: 6, marginTop: 6, flexWrap: 'wrap' }}>
                    {n.incident_id != null && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => {
                          setOpen(false);
                          onNavigateIncident?.(n.incident_id, 'incidents');
                        }}
                      >
                        <ExternalLink size={11} /> #{n.incident_id}
                      </button>
                    )}
                    {canAck && !n.acknowledged_at && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={busyId === n.notification_id}
                        onClick={() => ack(n.notification_id)}
                      >
                        <Check size={11} /> Acknowledge
                      </button>
                    )}
                    {n.acknowledged_at && (
                      <span className="dim" style={{ fontSize: 10, alignSelf: 'center' }}>Ack: {n.acknowledged_by}</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
          <div className="dim" style={{ fontSize: 10, marginTop: 8, textAlign: 'right' }}>
            Email channel: {summary?.email_mode || 'disabled'} · SIMULATION_ONLY
          </div>
        </div>
      )}
    </div>
  );
}
