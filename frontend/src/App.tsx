import { useCallback, useEffect, useState } from 'react';
import { fetchHealth, fetchModelInfo } from './api/client';
import type { HealthResponse, ModelInfoResponse } from './api/types';
import { LiveCameraPanel } from './components/LiveCameraPanel';
import { VideoUploadPanel } from './components/VideoUploadPanel';
import { LaneGuardIntro } from './components/LaneGuardIntro';
import { ImageAnalysisPanel } from './components/ImageAnalysisPanel';

type ActiveTab = 'live' | 'upload' | 'image';

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('live');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [modelInfo, setModelInfo] = useState<ModelInfoResponse | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [introVisible, setIntroVisible] = useState(() => {
    try {
      const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
      return !reduced && window.sessionStorage.getItem('laneguard-intro-seen') !== 'true';
    } catch {
      return false;
    }
  });

  useEffect(() => {
    if (introVisible) {
      try {
        window.sessionStorage.setItem('laneguard-intro-seen', 'true');
      } catch {
        // The intro still completes if storage is unavailable.
      }
    }
  }, [introVisible]);

  const finishIntro = useCallback(() => setIntroVisible(false), []);
  const replayIntro = useCallback(() => setIntroVisible(true), []);

  useEffect(() => {
    let mounted = true;
    void fetchModelInfo().then((info) => {
      if (mounted) setModelInfo(info);
    }).catch(() => { /* Keep the dashboard usable if optional model metadata is unavailable. */ });

    const checkBackend = async () => {
      try {
        const h = await fetchHealth();
        if (!mounted) return;
        setHealth(h);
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
    void checkBackend();
    const healthPoller = window.setInterval(() => void checkBackend(), 5000);
    return () => {
      mounted = false;
      window.clearInterval(healthPoller);
    };
  }, []);

  return (
    <>
      <div className="app-shell" aria-hidden={introVisible} inert={introVisible}>
      <header className="top-bar">
        <div className="brand-block">
          <span className="brand-monogram" aria-hidden="true">LG</span>
          <div>
            <p className="eyebrow">DRIVER ASSISTANCE / MONITOR</p>
            <h1 aria-label="LaneGuard"><span>Lane</span><span className="hero-highlight">Guard</span></h1>
            <p className="subtitle">
              Lane monitoring · Does not control the vehicle or provide autonomous steering
            </p>
          </div>
        </div>

        <div className="header-actions">
          <button type="button" className="btn btn-quiet replay-button" onClick={replayIntro}>
            <span aria-hidden="true">↻</span> Replay intro
          </button>
          <div className={`health-pill ${health ? 'health-pill--online' : 'health-pill--offline'}`} data-testid="backend-health" role="status">
            <span className={`status-dot ${health ? 'status-dot--ok' : 'status-dot--err'}`} />
            <span>
              {health ? <>Backend <strong>{health.status}</strong><span className="health-detail"> · {health.runtime} ({health.device})</span></> : 'Backend disconnected'}
            </span>
          </div>
        </div>
      </header>

      {backendError && (
        <div className="alert alert-error" role="alert">
          Backend connection error: {backendError}
        </div>
      )}

      {modelInfo && (
        <div className="model-domain-note" role="note">
          Model coverage: {modelInfo.training_domains.join(', ')}.
          {modelInfo.adaptation_status === 'baseline_only' && ' Indian-road adaptation is not yet validated.'}
          {modelInfo.evaluation_by_dataset && (
            <div className="domain-evaluations" aria-label="Evaluation results by dataset">
              {Object.entries(modelInfo.evaluation_by_dataset).map(([dataset, evaluation]) => (
                <span key={dataset}><strong>{dataset}</strong>: {evaluation.status === 'evaluated' && evaluation.metrics
                  ? Object.entries(evaluation.metrics).filter(([, value]) => value != null)
                    .map(([metric, value]) => `${metric} ${typeof value === 'number' ? value.toFixed(3) : value}`).join(' · ')
                  : 'not evaluated'}</span>
              ))}
            </div>
          )}
          {modelInfo.evaluation_by_condition && Object.keys(modelInfo.evaluation_by_condition).length > 0 && (
            <div className="domain-evaluations" aria-label="Evaluation results by road condition">
              {Object.entries(modelInfo.evaluation_by_condition).map(([condition, metrics]) => (
                <span key={condition}><strong>{condition.replaceAll('_', ' ')}</strong>: {Object.entries(metrics)
                  .filter(([, value]) => value != null && typeof value === 'number')
                  .map(([metric, value]) => `${metric} ${value!.toFixed(3)}`).join(' · ')}</span>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="app-workspace">
        <nav className={`tab-nav gear-console gear-console--${activeTab}`} aria-label="Application modes" role="tablist">
          <button type="button" role="tab" id="tab-live" aria-label="Mode A: Live Camera" aria-controls="panel-live" aria-selected={activeTab === 'live'} className={`tab-btn ${activeTab === 'live' ? 'is-active' : ''}`} onClick={() => setActiveTab('live')}>
            <NavIcon name="camera" /><span><small>MODE A</small>Live camera</span>
          </button>
          <div className="gear-shifter" aria-hidden="true"><span className="gear-slot" /><span className="gear-lever"><span className="gear-knob">LG</span></span></div>
          <button type="button" role="tab" id="tab-upload" aria-label="Mode B: Video Upload & Report" aria-controls="panel-upload" aria-selected={activeTab === 'upload'} className={`tab-btn ${activeTab === 'upload' ? 'is-active' : ''}`} onClick={() => setActiveTab('upload')}>
            <NavIcon name="upload" /><span><small>MODE B</small>Video analysis</span>
          </button>
          <button type="button" role="tab" id="tab-image" aria-label="Image analysis" aria-controls="panel-image" aria-selected={activeTab === 'image'} className={`tab-btn image-tab ${activeTab === 'image' ? 'is-active' : ''}`} onClick={() => setActiveTab('image')}>
            <NavIcon name="image" /><span><small>MODE C</small>Image analysis</span>
          </button>
        </nav>

        <main className="main-content" id={`panel-${activeTab}`} role="tabpanel" aria-labelledby={`tab-${activeTab}`} tabIndex={0}>
          {activeTab === 'live' && <LiveCameraPanel />}
          {activeTab === 'upload' && <VideoUploadPanel />}
          {activeTab === 'image' && <ImageAnalysisPanel />}
        </main>
      </div>
      </div>
      {introVisible && <LaneGuardIntro onSkip={finishIntro} />}
    </>
  );
}

function NavIcon({ name }: { name: 'camera' | 'upload' | 'image' }) {
  const common = { width: 20, height: 20, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true as const };
  if (name === 'camera') return <svg {...common}><path d="M4 7.5h3l1.5-2h7l1.5 2h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></svg>;
  if (name === 'upload') return <svg {...common}><path d="M12 15V4m0 0L8 8m4-4 4 4" /><path d="M5 14v5h14v-5" /></svg>;
  if (name === 'image') return <svg {...common}><rect x="3.5" y="4" width="17" height="16" rx="2" /><circle cx="9" cy="10" r="1.5" /><path d="m5 17 5-5 3 3 2-2 4 4" /></svg>;
  return <svg {...common}><path d="M12 4v16M4 12h16" /></svg>;
}

export default App;
