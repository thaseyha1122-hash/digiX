import { create } from 'zustand';
import type { UserProfile } from '@digix/types';

type ThemeMode = 'dark' | 'light';

interface AppState {
  token: string | null;
  user: UserProfile | null;
  theme: ThemeMode;
  sidebarCollapsed: boolean;
  setAuth: (token: string, user: UserProfile) => void;
  setUser: (user: UserProfile | null) => void;
  logout: () => void;
  toggleTheme: () => void;
  toggleSidebar: () => void;
}

const TOKEN_KEY = 'digix_auth_token';
const THEME_KEY = 'digix_theme';

const initialTheme = (localStorage.getItem(THEME_KEY) as ThemeMode) || 'dark';
document.documentElement.dataset.theme = initialTheme;

export const useAppStore = create<AppState>((set) => ({
  token: localStorage.getItem(TOKEN_KEY),
  user: null,
  theme: initialTheme,
  sidebarCollapsed: false,
  setAuth: (token, user) => {
    localStorage.setItem(TOKEN_KEY, token);
    set({ token, user });
  },
  setUser: (user) => set({ user }),
  logout: () => {
    localStorage.removeItem(TOKEN_KEY);
    set({ token: null, user: null });
  },
  toggleTheme: () =>
    set((state) => {
      const next: ThemeMode = state.theme === 'dark' ? 'light' : 'dark';
      localStorage.setItem(THEME_KEY, next);
      document.documentElement.dataset.theme = next;
      return { theme: next };
    }),
  toggleSidebar: () => set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),
}));
