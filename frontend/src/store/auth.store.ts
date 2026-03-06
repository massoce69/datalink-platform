import { create } from 'zustand';

export type UserRole = 'admin' | 'analyst' | 'investigator' | 'viewer' | 'auditor';

export interface User {
  id: string;
  username: string;
  role: UserRole;
  mfaEnabled: boolean;
}

interface AuthState {
  token:   string | null;
  user:    User | null;
  setAuth: (token: string, user: User) => void;
  logout:  () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token:   localStorage.getItem('dl_token'),
  user:    (() => { try { return JSON.parse(localStorage.getItem('dl_user') ?? 'null'); } catch { return null; } })(),
  setAuth: (token, user) => {
    localStorage.setItem('dl_token', token);
    localStorage.setItem('dl_user', JSON.stringify(user));
    set({ token, user });
  },
  logout: () => {
    localStorage.removeItem('dl_token');
    localStorage.removeItem('dl_user');
    set({ token: null, user: null });
  },
}));
