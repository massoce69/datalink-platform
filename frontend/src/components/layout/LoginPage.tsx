import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { authApi } from '../../api/client';
import { useAuthStore } from '../../store/auth.store';

export default function LoginPage() {
  const [username, setUsername]    = useState('');
  const [password, setPassword]    = useState('');
  const [totpCode, setTotpCode]    = useState('');
  const [needMfa,  setNeedMfa]     = useState(false);
  const [loading,  setLoading]     = useState(false);
  const [error,    setError]       = useState<string | null>(null);
  const { setAuth } = useAuthStore();
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const { data } = await authApi.login(username, password, needMfa ? totpCode : undefined);
      setAuth(data.accessToken, data.user);
      navigate('/', { replace: true });
    } catch (err: any) {
      const msg: string = err.response?.data?.message ?? err.message ?? 'Erreur de connexion';
      if (msg.toLowerCase().includes('totp')) {
        setNeedMfa(true);
        setError('Code TOTP requis');
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-logo">
          <div style={{ fontSize: 32, marginBottom: 8 }}>⚡</div>
          <h1>DATALINK</h1>
          <p>Intelligence & Analytics Platform</p>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label">Identifiant</label>
            <input
              className="form-input"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label">Mot de passe</label>
            <input
              className="form-input"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          {needMfa && (
            <div className="form-group">
              <label className="form-label">Code TOTP (2FA)</label>
              <input
                className="form-input"
                type="text"
                placeholder="000000"
                maxLength={6}
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                required
              />
            </div>
          )}

          {error && (
            <div style={{ background: 'rgba(239,68,68,.12)', color: '#f87171', borderRadius: 'var(--radius)', padding: '8px 12px', marginBottom: 12, fontSize: 13 }}>
              {error}
            </div>
          )}

          <button className="btn btn-primary" type="submit" disabled={loading} style={{ width: '100%', justifyContent: 'center' }}>
            {loading ? <span className="spinner" /> : 'Connexion'}
          </button>
        </form>

        <div style={{ marginTop: 20, padding: '12px', background: 'var(--bg-elevated)', borderRadius: 'var(--radius)', fontSize: 12, color: 'var(--text-muted)' }}>
          <strong style={{ color: 'var(--text-secondary)' }}>Comptes démo :</strong><br />
          admin / admin1234 · analyst / analyst1234
        </div>
      </div>
    </div>
  );
}
