import React, { useState } from 'react';
import { Eye, EyeOff, Lock, ShieldCheck } from 'lucide-react';

export function LoginPage({ onLogin }) {
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!identifier.trim() || !password) {
      setError('Please enter your username/email and password.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      await onLogin(identifier.trim(), password);
    } catch (err) {
      setError(err?.message || 'Sign-in failed. Please verify your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20, background: 'radial-gradient(circle at top, #132242 0%, #080d18 60%)' }}>
      <div className="card" style={{ width: '100%', maxWidth: 420, padding: 28, boxShadow: '0 24px 60px rgba(0,0,0,0.45)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8 }}>
          <div className="brand-dot" />
          <div>
            <div style={{ fontSize: 19, fontWeight: 750, letterSpacing: '0.02em' }}>AURA-Ops</div>
            <div className="dim" style={{ fontSize: 12 }}>Active Uncertainty-Guided Cloud AIOps</div>
          </div>
        </div>

        <div className="row" style={{ marginTop: 10, marginBottom: 18 }}>
          <span className="sim-pill">SIMULATION_ONLY</span>
          <span className="badge badge-blue"><ShieldCheck size={11} /> HttpOnly + CSRF</span>
        </div>

        {error && <div className="banner-err" role="alert">{error}</div>}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 12, color: 'var(--text-muted)' }}>
            Username or Email
            <input
              className="input"
              type="text"
              autoComplete="username"
              placeholder="admin or admin@example.local"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              disabled={loading}
              style={{ width: '100%', padding: '10px 12px', fontSize: 13 }}
            />
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: 12, color: 'var(--text-muted)' }}>
            Password
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
              <input
                className="input"
                type={showPw ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="Enter password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={loading}
                style={{ width: '100%', padding: '10px 38px 10px 12px', fontSize: 13 }}
              />
              <button
                type="button"
                aria-label={showPw ? 'Hide password' : 'Show password'}
                onClick={() => setShowPw((v) => !v)}
                style={{ position: 'absolute', right: 8, background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', display: 'flex' }}
              >
                {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </label>

          <button className="btn btn-primary" type="submit" disabled={loading} style={{ justifyContent: 'center', padding: '10px 14px', fontSize: 13, marginTop: 4 }}>
            <Lock size={14} /> {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        <div className="dim" style={{ fontSize: 11, marginTop: 18, lineHeight: 1.5 }}>
          First-time setup: bootstrap an administrator account locally via <span className="mono">backend/scripts/create_admin.py</span>. Passwords use Argon2id hashing.
        </div>
      </div>
    </div>
  );
}
