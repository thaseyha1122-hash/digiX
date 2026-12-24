import { NavLink, Outlet } from 'react-router-dom';
import {
  AudioLines,
  Bot,
  Captions,
  Cpu,
  Download,
  Film,
  FolderKanban,
  Home,
  Languages,
  ListChecks,
  LogOut,
  Library,
  Mic,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Sparkles,
  Sun,
  Video,
  Wand2,
  Workflow,
} from 'lucide-react';
import { APP_INFO } from '@digix/shared';
import { useAppStore } from '../stores/useAppStore';

const MAIN_NAV = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/translator', label: 'AI Video Translator', icon: Languages },
  { to: '/generator', label: 'AI Video Generator', icon: Video },
  { to: '/voice', label: 'AI Voice Studio', icon: Mic },
  { to: '/voice-changer', label: 'AI Voice Changer', icon: Wand2 },
  { to: '/subtitles', label: 'AI Subtitle Studio', icon: Captions },
  { to: '/editor', label: 'Video Editor', icon: Film },
  { to: '/audio', label: 'Audio Studio', icon: AudioLines },
  { to: '/downloader', label: 'Media Downloader', icon: Download },
  { to: '/agents', label: 'AI Agents', icon: Bot },
  { to: '/automation', label: 'Automation', icon: Workflow },
  { to: '/projects', label: 'Projects', icon: FolderKanban },
  { to: '/queue', label: 'Render Queue', icon: ListChecks },
  { to: '/library', label: 'Media Library', icon: Library },
  { to: '/models', label: 'AI Models', icon: Cpu },
];

export function StudioLayout() {
  const { user, theme, sidebarCollapsed, toggleTheme, toggleSidebar, logout } = useAppStore();

  return (
    <div className="flex h-screen overflow-hidden bg-[var(--dx-bg)] text-[var(--dx-text)]">
      {/* Sidebar */}
      <aside
        className={`flex flex-col shrink-0 border-r border-[var(--dx-border)] bg-[var(--dx-sidebar)] transition-all duration-200 ${
          sidebarCollapsed ? 'w-16' : 'w-60'
        }`}
      >
        <div className="flex h-14 items-center justify-between px-3 border-b border-[var(--dx-border)]">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="h-8 w-8 shrink-0 rounded-lg bg-[var(--dx-primary)] flex items-center justify-center text-white">
              <Sparkles className="h-4 w-4" />
            </div>
            {!sidebarCollapsed && (
              <div className="truncate">
                <div className="text-sm font-semibold leading-tight truncate">DigiX AI Studio</div>
                <div className="text-[10px] text-[var(--dx-muted)] truncate">
                  {APP_INFO.company}
                </div>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={toggleSidebar}
            title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="rounded-md p-1 text-[var(--dx-muted)] hover:bg-[var(--dx-surface-hover)] hover:text-[var(--dx-text)]"
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-2 space-y-0.5">
          {MAIN_NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                title={sidebarCollapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition ${
                    isActive
                      ? 'bg-[var(--dx-primary)]/15 text-[var(--dx-secondary)]'
                      : 'text-[var(--dx-muted)] hover:bg-[var(--dx-surface-hover)] hover:text-[var(--dx-text)]'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        {/* Bottom area: Settings, account, app info */}
        <div className="border-t border-[var(--dx-border)] p-2 space-y-1">
          <NavLink
            to="/settings"
            title={sidebarCollapsed ? 'Settings' : undefined}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition ${
                isActive
                  ? 'bg-[var(--dx-primary)]/15 text-[var(--dx-secondary)]'
                  : 'text-[var(--dx-muted)] hover:bg-[var(--dx-surface-hover)] hover:text-[var(--dx-text)]'
              }`
            }
          >
            <Settings className="h-4 w-4 shrink-0" />
            {!sidebarCollapsed && <span className="truncate">Settings</span>}
          </NavLink>

          <button
            type="button"
            onClick={toggleTheme}
            title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium text-[var(--dx-muted)] hover:bg-[var(--dx-surface-hover)] hover:text-[var(--dx-text)] transition"
          >
            {theme === 'dark' ? (
              <Sun className="h-4 w-4 shrink-0" />
            ) : (
              <Moon className="h-4 w-4 shrink-0" />
            )}
            {!sidebarCollapsed && (
              <span className="truncate">{theme === 'dark' ? 'Light Mode' : 'Dark Mode'}</span>
            )}
          </button>

          {!sidebarCollapsed && user && (
            <div className="mt-1 flex items-center justify-between rounded-lg bg-[var(--dx-surface)] px-2.5 py-2">
              <div className="min-w-0">
                <div className="truncate text-xs font-medium text-[var(--dx-text)]">
                  {user.full_name}
                </div>
                <div className="truncate text-[10px] text-[var(--dx-muted)] uppercase">
                  {user.plan_code} plan · v{APP_INFO.version}
                </div>
              </div>
              <button
                type="button"
                onClick={logout}
                title="Sign out"
                className="rounded-md p-1.5 text-[var(--dx-muted)] hover:text-red-400 hover:bg-[var(--dx-surface-hover)]"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-7xl px-6 py-6">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
