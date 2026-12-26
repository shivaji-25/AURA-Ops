import React, { useState } from 'react';
import { UserPlus } from 'lucide-react';
import { Badge, fmtTime } from '../components/Badge';

const ROLES = ['VIEWER', 'OPERATOR', 'APPROVER', 'ADMIN'];

export function UsersPage({ users, currentUsername, onCreateUser, onUpdateUser }) {
  const [form, setForm] = useState({ username: '', email: '', password: '', role: 'VIEWER' });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await onCreateUser(form);
      setForm({ username: '', email: '', password: '', role: 'VIEWER' });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="card">
        <div className="card-title"><span>Create User Account (ADMIN only)</span></div>
        <form onSubmit={submit} className="row" style={{ gap: 10 }}>
          <input className="input" placeholder="username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required minLength={3} />
          <input className="input" placeholder="email@local" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          <input className="input" placeholder="password (min 8)" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required minLength={8} />
          <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
          <button className="btn btn-primary" type="submit" disabled={submitting}><UserPlus size={13} /> Add User</button>
        </form>
      </div>

      <div className="card mt">
        <div className="card-title"><span>User Directory ({users.length})</span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Username</th><th>Email</th><th>Role</th><th>Status</th><th>Last Login</th><th>Actions</th></tr></thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.user_id}>
                  <td className="mono">#{u.user_id}</td>
                  <td className="mono">{u.username}</td>
                  <td className="dim">{u.email}</td>
                  <td>
                    <select className="input" value={u.role} onChange={(e) => onUpdateUser(u.user_id, { role: e.target.value })}>
                      {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                  </td>
                  <td><Badge value={u.is_active ? 'OK' : 'FAILED'} label={u.is_active ? 'ACTIVE' : 'INACTIVE'} /></td>
                  <td className="dim">{fmtTime(u.last_login_at)}</td>
                  <td>
                    <button
                      className={u.is_active ? 'btn btn-danger btn-sm' : 'btn btn-sm'}
                      disabled={u.username === currentUsername && u.is_active}
                      onClick={() => onUpdateUser(u.user_id, { is_active: !u.is_active })}
                    >
                      {u.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </td>
                </tr>
              ))}
              {users.length === 0 && <tr><td colSpan={7} className="empty">No users found.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
