import { create } from 'zustand';
import { api } from '../api/client';
import type { User } from '../types';

interface AuthState {
  user: User | null;
  token: string | null;
  loading: boolean;
  initialized: boolean;
  initialize: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  token: localStorage.getItem('agentflow_token'),
  loading: false,
  initialized: false,

  initialize: async () => {
    const token = localStorage.getItem('agentflow_token');
    if (!token) {
      set({ user: null, token: null, initialized: true });
      return;
    }
    try {
      const user = await api.auth.me();
      set({ user, token, initialized: true });
    } catch {
      localStorage.removeItem('agentflow_token');
      set({ user: null, token: null, initialized: true });
    }
  },

  login: async (email, password) => {
    set({ loading: true });
    try {
      const res = await api.auth.login({ email, password });
      localStorage.setItem('agentflow_token', res.access_token);
      set({ user: res.user, token: res.access_token, loading: false, initialized: true });
    } catch (err) {
      set({ loading: false });
      throw err;
    }
  },

  register: async (email, fullName, password) => {
    set({ loading: true });
    try {
      const res = await api.auth.register({ email, full_name: fullName, password });
      localStorage.setItem('agentflow_token', res.access_token);
      set({ user: res.user, token: res.access_token, loading: false, initialized: true });
    } catch (err) {
      set({ loading: false });
      throw err;
    }
  },

  logout: async () => {
    try {
      await api.auth.logout();
    } catch {
      // Ignore network errors on logout
    } finally {
      localStorage.removeItem('agentflow_token');
      set({ user: null, token: null });
    }
  },
}));
