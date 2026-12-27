import React from 'react';
import { AlertTriangle, CheckCircle2, RefreshCw, X } from 'lucide-react';
import { fmtTime } from './Badge';

export function LiveHealthToasts({ notifications = [], onDismiss, onOpenIncident }) {
  if (!notifications || notifications.length === 0) return null;

  return (
    <div
      className="live-toast-stack"
      role="status"
      aria-live="polite"
      aria-label="Live service health notifications"
      style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 14 }}
    >
      {notifications.map((n) => {
        const isDown = n.tone === 'down';
        const isUp = n.tone === 'up';
        const border = isDown ? 'rgba(239,68,68,0.45)' : (isUp ? 'rgba(34,197,94,0.45)' : 'rgba(56,189,248,0.4)');
        const bg = isDown ? 'rgba(239,68,68,0.12)' : (isUp ? 'rgba(34,197,94,0.12)' : 'rgba(56,189,248,0.12)');
        const Icon = isDown ? AlertTriangle : (isUp ? CheckCircle2 : RefreshCw);
        const iconColor = isDown ? '#ef4444' : (isUp ? '#22c55e' : '#38bdf8');

        return (
          <div
            key={n.id}
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              justifyContent: 'space-between',
              gap: 12,
              padding: '10px 14px',
              borderRadius: 10,
              border: `1px solid ${border}`,
              background: bg,
              color: 'var(--text)',
            }}
          >
            <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', minWidth: 0 }}>
              <Icon size={16} color={iconColor} style={{ flexShrink: 0, marginTop: 2 }} />
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 650, fontSize: 13 }}>{n.title}</div>
                <div className="dim" style={{ fontSize: 11, marginTop: 2, display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                  <span>Time: {fmtTime(n.observed_at)}</span>
                  {n.last_success_at && <span>Last healthy: {fmtTime(n.last_success_at)}</span>}
                  {n.observed_downtime_sec != null && isUp && (
                    <span>Downtime: {n.observed_downtime_sec}s</span>
                  )}
                  {n.health_source && <span>Source: {n.health_source}</span>}
                </div>
                {n.health_reason && (
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{n.health_reason}</div>
                )}
                {n.incident_id != null && onOpenIncident && (
                  <button
                    className="btn btn-sm"
                    style={isDown ? { marginTop: 6, background: '#16a34a', borderColor: '#16a34a', color: '#fff' } : { marginTop: 6 }}
                    onClick={() => onOpenIncident(n.incident_id)}
                  >
                    {isDown ? `View & Resolve ${n.incident_key || `#${n.incident_id}`}` : `View Incident ${n.incident_key || `#${n.incident_id}`}`}
                  </button>
                )}
              </div>
            </div>
            {onDismiss && (
              <button
                className="btn btn-sm"
                onClick={() => onDismiss(n.id)}
                aria-label={`Dismiss notification for ${n.display_name}`}
                style={{ flexShrink: 0 }}
              >
                <X size={12} />
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
