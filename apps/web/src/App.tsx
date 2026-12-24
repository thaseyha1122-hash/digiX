import { useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { StudioLayout } from './layouts/StudioLayout';
import { api } from './lib/api';
import { AgentsPage } from './pages/AgentsPage';
import { AudioStudioPage } from './pages/AudioStudioPage';
import { AuthPage } from './pages/AuthPage';
import { AutomationPage } from './pages/AutomationPage';
import { HomePage } from './pages/HomePage';
import { MediaDownloaderPage } from './pages/MediaDownloaderPage';
import { MediaLibraryPage } from './pages/MediaLibraryPage';
import { ModelsPage } from './pages/ModelsPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { RenderQueuePage } from './pages/RenderQueuePage';
import { SettingsPage } from './pages/SettingsPage';
import { SubtitlesPage } from './pages/SubtitlesPage';
import { TranslatorPage } from './pages/TranslatorPage';
import { VideoEditorPage } from './pages/VideoEditorPage';
import { VideoGeneratorPage } from './pages/VideoGeneratorPage';
import { VoiceChangerPage } from './pages/VoiceChangerPage';
import { VoiceStudioPage } from './pages/VoiceStudioPage';
import { useAppStore } from './stores/useAppStore';

export function App() {
  const { token, user, setUser, logout } = useAppStore();

  useEffect(() => {
    if (!token) return;
    let active = true;
    api
      .me()
      .then((profile) => {
        if (active) setUser(profile);
      })
      .catch(() => {
        if (active) logout();
      });
    return () => {
      active = false;
    };
  }, [token, setUser, logout]);

  if (!token) {
    return <AuthPage />;
  }

  if (!user) {
    return (
      <div className="flex h-screen items-center justify-center bg-[var(--dx-bg)] text-sm text-[var(--dx-muted)]">
        Loading DigiX AI Studio...
      </div>
    );
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<StudioLayout />}>
          <Route index element={<HomePage />} />
          <Route path="projects" element={<ProjectsPage />} />
          <Route path="queue" element={<RenderQueuePage />} />
          <Route path="models" element={<ModelsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="translator" element={<TranslatorPage />} />
          <Route path="generator" element={<VideoGeneratorPage />} />
          <Route path="voice" element={<VoiceStudioPage />} />
          <Route path="voice-changer" element={<VoiceChangerPage />} />
          <Route path="subtitles" element={<SubtitlesPage />} />
          <Route path="editor" element={<VideoEditorPage />} />
          <Route path="audio" element={<AudioStudioPage />} />
          <Route path="downloader" element={<MediaDownloaderPage />} />
          <Route path="agents" element={<AgentsPage />} />
          <Route path="automation" element={<AutomationPage />} />
          <Route path="library" element={<MediaLibraryPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
