import React, { useEffect, useState } from 'react';
import { api } from './api/client.js';
import AIProviderManagerView from './components/AIProviderManagerView.jsx';
import AutomationCenterView from './components/AutomationCenterView.jsx';
import BrandManagementView from './components/BrandManagementView.jsx';
import CampaignManagerView from './components/CampaignManagerView.jsx';
import CaptionGeneratorView from './components/CaptionGeneratorView.jsx';
import ContentCalendarView from './components/ContentCalendarView.jsx';
import ContentStudioView from './components/ContentStudioView.jsx';
import DashboardView from './components/DashboardView.jsx';
import FacebookIntegrationView from './components/FacebookIntegrationView.jsx';
import GraphicDesignerView from './components/GraphicDesignerView.jsx';
import MarketingAnalyticsView from './components/MarketingAnalyticsView.jsx';
import MediaLibraryView from './components/MediaLibraryView.jsx';
import Office3DView from './components/Office3DView.jsx';
import ResourceMonitorView from './components/ResourceMonitorView.jsx';
import SystemSettingsView from './components/SystemSettingsView.jsx';
import VideoEditorView from './components/VideoEditorView.jsx';

const NAV_ITEMS = [
  { id: 'dashboard', label: '1. Dashboard', phase: 'Live', live: true },
  { id: 'team', label: '2. AI Marketing Team (3D Office)', phase: 'Live', live: true },
  { id: 'campaigns', label: '3. Campaign Manager', phase: 'Live', live: true },
  { id: 'studio', label: '4. Content Studio', phase: 'Live', live: true },
  { id: 'designer', label: '5. Graphic Designer', phase: 'Live', live: true },
  { id: 'video', label: '6. Video & Reels Editor (CutFlow)', phase: 'Live', live: true },
  { id: 'captions', label: '7. Caption Generator', phase: 'Live', live: true },
  { id: 'social', label: '8. Social Media Manager', phase: 'Live', live: true },
  { id: 'calendar', label: '9. Content Calendar', phase: 'Live', live: true },
  { id: 'facebook', label: '10. Facebook Integration', phase: 'Live', live: true },
  { id: 'media', label: '11. Media Library', phase: 'Live', live: true },
  { id: 'analytics', label: '12. Marketing Analytics', phase: 'Live', live: true },
  { id: 'providers', label: '13. AI Provider Manager', phase: 'Live', live: true },
  { id: 'automation', label: '14. Automation Center', phase: 'Live', live: true },
  { id: 'brand', label: '15. Brand Management', phase: 'Live', live: true },
  { id: 'resources', label: '16. Resource Monitor', phase: 'Live', live: true },
  { id: 'settings', label: '17. System Settings', phase: 'Live', live: true },
];

export default function App() {
  const [activeId, setActiveId] = useState('dashboard');
  const [reopenAsset, setReopenAsset] = useState(null);
  const [theme, setTheme] = useState(() => localStorage.getItem('lama_theme') || 'dark');
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('lama_theme', theme);
  }, [theme]);

  const loadSummary = async () => {
    setError('');
    try {
      const data = await api.getDashboardSummary(false);
      setSummary(data);
    } catch (err) {
      setError(`Backend unavailable: ${err.message}`);
    }
  };

  useEffect(() => {
    loadSummary();
  }, []);

  const currentItem = NAV_ITEMS.find((n) => n.id === activeId) || NAV_ITEMS[0];

  const handleReopenPoster = (asset) => {
    setReopenAsset(asset);
    setActiveId('designer');
  };

  const renderView = () => {
    if (activeId === 'dashboard') return <DashboardView summary={summary} onNavigate={setActiveId} onRefresh={loadSummary} />;
    if (activeId === 'team') return <Office3DView />;
    if (activeId === 'campaigns') return <CampaignManagerView onNavigate={setActiveId} />;
    if (activeId === 'studio') return <ContentStudioView onNavigate={setActiveId} />;
    if (activeId === 'designer') return <GraphicDesignerView reopenAsset={reopenAsset} onClearReopen={() => setReopenAsset(null)} />;
    if (activeId === 'video') return <VideoEditorView />;
    if (activeId === 'captions') return <CaptionGeneratorView />;
    if (activeId === 'social' || activeId === 'calendar') return <ContentCalendarView />;
    if (activeId === 'facebook') return <FacebookIntegrationView />;
    if (activeId === 'media') return <MediaLibraryView onReopenPoster={handleReopenPoster} />;
    if (activeId === 'analytics') return <MarketingAnalyticsView />;
    if (activeId === 'providers') return <AIProviderManagerView onUpdated={loadSummary} />;
    if (activeId === 'automation') return <AutomationCenterView />;
    if (activeId === 'brand') return <BrandManagementView onUpdated={loadSummary} />;
    if (activeId === 'resources') return <ResourceMonitorView onLimitsUpdated={loadSummary} />;
    return <SystemSettingsView />;
  };

  const ram = summary?.hardware?.memory;
  const cpu = summary?.hardware?.cpu;
  const lowRes = summary?.hardware?.low_resource_mode?.active;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-header">
          <h1>Local AI Marketing Agency</h1>
          <span>v1.0 · Hybrid Multi-Agent + 3D Office</span>
        </div>
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            className={`nav-item ${activeId === item.id ? 'active' : ''}`}
            onClick={() => setActiveId(item.id)}
          >
            <span>{item.label}</span>
            <span className={`phase-tag ${item.live ? 'live' : ''}`}>{item.phase}</span>
          </button>
        ))}
      </aside>

      <div className="main-area">
        <header className="top-bar">
          <strong>{currentItem.label}</strong>
          <div className="top-bar-metrics">
            {ram && (
              <span className={`pill ${ram.memory_pressure ? 'warn' : 'ok'}`}>
                Free RAM: {ram.available_gb} GB
              </span>
            )}
            {cpu && <span className="pill">CPU: {cpu.utilization_percent}%</span>}
            <span className="pill">{lowRes ? 'Low Resource Mode: ON' : 'Low Resource Mode: OFF'}</span>
            <button
              className="btn btn-secondary"
              onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            >
              {theme === 'dark' ? 'Light Theme' : 'Dark Theme'}
            </button>
          </div>
        </header>

        <main className="content-container">
          {error && <div className="error-banner">{error}</div>}
          {renderView()}
        </main>
      </div>
    </div>
  );
}
