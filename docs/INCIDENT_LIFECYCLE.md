# AURA-Ops — Incident Lifecycle (`INCIDENT_LIFECYCLE.md`)

## Validated Transitions (`ALLOWED_TRANSITIONS`)

| From | Allowed Targets |
| :--- | :--- |
| `OPEN` | `INVESTIGATING`, `ESCALATED`, `CLOSED` |
| `INVESTIGATING` | `AWAITING_APPROVAL`, `ESCALATED`, `RESOLVED`, `CLOSED` |
| `AWAITING_APPROVAL` | `REMEDIATING`, `INVESTIGATING`, `ESCALATED`, `CLOSED` |
| `REMEDIATING` | `VERIFYING`, `ESCALATED` |
| `VERIFYING` | `RESOLVED`, `INVESTIGATING`, `ESCALATED` |
| `RESOLVED` | `CLOSED`, `INVESTIGATING` (clears `resolved_at` on reopen) |
| `ESCALATED` | `INVESTIGATING`, `CLOSED` |
| `CLOSED` | `INVESTIGATING` (clears `resolved_at` on reopen) |

- Invalid transitions return `HTTP 409 INVALID_STATE_TRANSITION`.
- Automatic availability incidents use `correlation_window_key = "health:down:<service>"` and `source = "AUTO_DETECTED"`; duplicate open incidents are prevented across repeated `3s` checks.
- Simulated remediation (`SIMULATION_ONLY`) **never** auto-closes real incidents.
- Verified service recovery (`2` distinct healthy checks) resolves **only** the matching `health:down:<service>` incident and logs `action_performed_by_aura_ops="NONE"`.
