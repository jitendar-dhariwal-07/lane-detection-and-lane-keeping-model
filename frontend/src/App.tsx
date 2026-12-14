import { useEffect, useState } from 'react';
import { fetchHealth, fetchModelInfo } from './api/client';
import type { HealthResponse, ModelInfoResponse } from './api/types';
import { LiveCameraPanel } from './components/LiveCameraPanel';
import { ModelInfoPanel } from './components/ModelInfoPanel';
import { VideoUploadPanel } from './components/VideoUploadPanel';

type ActiveTab = 'live' | 'upload' | 'model';

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('live');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [modelInfo, setModelInfo] = useState<ModelInfoResponse | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      try {
        const [h, m] = await Promise.all([fetchHealth(), fetchModelInfo()]);
        if (!mounted) return;
        setHealth(h);
        setModelInfo(m);
        setBackendError(null);
      } catch (err) {
        if (!mounted) return;
        setBackendError(
          err instanceof Error
            ? err.message
            : 'Unable to reach FastAPI backend. Ensure it is running on port 8000.',
        );
      }
    };
    void load();
    return () => {
      mounted = false;
    };
  }, []);

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div>
          <h1>LaneGuard — Lane Detection &amp; Lane Keeping</h1>
          <p className="subtitle">
            APSI Internship Project 3 · Learner-driver lane monitoring prototype (does not
            control the vehicle or provide autonomous steering)
          </p>
        </div>

        <div className="health-pill" data-testid="backend-health">
          {health ? (
            <>
              <span className="status-dot status-dot--ok" />
              <span>
                Backend: <strong>{health.status}</strong> · {health.runtime} ({health.device})
              </span>
            </>
          ) : (
            <>
              <span className="status-dot status-dot--err" />
              <span>Backend: disconnected</span>
            </>
          )}
        </div>
      </header>

      {backendError && (
        <div className="alert alert-error" role="alert">
          Backend connection error: {backendError}
        </div>
      )}

      <nav className="tab-nav" aria-label="Application modes">
        <button
          type="button"
          className={`tab-btn ${activeTab === 'live' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('live')}
        >
          Mode A: Live Camera
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === 'upload' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('upload')}
        >
          Mode B: Video Upload &amp; Report
        </button>
        <button
          type="button"
          className={`tab-btn ${activeTab === 'model' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('model')}
        >
          Model Info &amp; Limits
        </button>
      </nav>

      <main className="main-content">
        {activeTab === 'live' && <LiveCameraPanel />}
        {activeTab === 'upload' && <VideoUploadPanel />}
        {activeTab === 'model' && (
          <ModelInfoPanel modelInfo={modelInfo} error={backendError} />
        )}
      </main>
    </div>
  );
}

export default App;
