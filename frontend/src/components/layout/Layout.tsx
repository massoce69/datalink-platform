import React from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { useAuthStore } from '../../store/auth.store';

const NAV = [
  { to: '/',           icon: '📊', label: 'Dashboard',     roles: ['admin','analyst','investigator','viewer','auditor'] },
  { to: '/graph',      icon: '🕸️', label: 'Graphe',        roles: ['admin','analyst','investigator'] },
  { to: '/map',        icon: '🗺️', label: 'Carte SIG',      roles: ['admin','analyst','investigator','operator'] },
  { to: '/timeline',   icon: '📅', label: 'Timeline',       roles: ['admin','analyst','investigator'] },
  { to: '/search',     icon: '🔍', label: 'Recherche',      roles: ['admin','analyst','investigator','viewer','auditor'] },
  { to: '/alerts',     icon: '🚨', label: 'Alertes',        roles: ['admin','analyst','investigator'] },
  { to: '/collaborate',icon: '🤝', label: 'Collaboration',  roles: ['admin','analyst','investigator','auditor'] },
];

interface LayoutProps { children: React.ReactNode; }

export default function Layout({ children }: LayoutProps) {
  const { user, logout } = useAuthStore();
  const navigate = useNavigate();

  const handleLogout = () => { logout(); navigate('/login'); };

  const visibleNav = NAV.filter(
    (n) => !user || (n.roles as string[]).includes(user.role),
  );

  return (
    <div className="app-shell">
      {/* ── Topbar ── */}
      <header className="topbar">
        <div className="topbar-brand">
          <div className="icon">⚡</div>
          <span>DATALINK</span>
          <span style={{ fontWeight: 300, color: 'var(--text-muted)', fontSize: 12 }}>Intelligence Platform</span>
        </div>

        <div style={{ flex: 1, maxWidth: 420, padding: '0 24px' }}>
          <div className="search-bar" onClick={() => navigate('/search')} style={{ cursor: 'text' }}>
            <span className="search-icon">🔍</span>
            <input readOnly placeholder="Recherche globale…" style={{ cursor: 'text' }} />
          </div>
        </div>

        <div className="topbar-right">
          <div style={{ fontSize: 12, color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: 'var(--color-success)', display: 'inline-block' }} />
            <span>{user?.username}</span>
            <span className="badge badge-info" style={{ marginLeft: 4 }}>{user?.role}</span>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={handleLogout}>Déconnexion</button>
        </div>
      </header>

      <div className="app-body">
        {/* ── Sidebar ── */}
        <aside className="sidebar">
          <div className="sidebar-section">Navigation</div>
          <nav>
            {visibleNav.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.to === '/'}
                className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
              >
                <span className="nav-icon">{n.icon}</span>
                {n.label}
              </NavLink>
            ))}
          </nav>

          <div style={{ flex: 1 }} />

          <div style={{ padding: '12px', borderTop: '1px solid var(--border)', fontSize: 10, color: 'var(--text-muted)' }}>
            DataLink v1.0.0 · {new Date().getFullYear()}
          </div>
        </aside>

        {/* ── Main ── */}
        <main className="page-main">
          {children}
        </main>
      </div>
    </div>
  );
}
