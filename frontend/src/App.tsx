import { useCallback, useEffect, useState } from 'react';
import { fetchHealth, fetchModelInfo } from './api/client';
import type { HealthResponse, ModelInfoResponse, VehicleReference } from './api/types';
import { LiveCameraPanel } from './components/LiveCameraPanel';
import { VideoUploadPanel } from './components/VideoUploadPanel';
import { CityRoad } from './components/CityRoad';
import { WeeklyPerformance } from './components/WeeklyPerformance';
import { LaneGuardIntro } from './components/LaneGuardIntro';

type ActiveTab = 'live' | 'upload' | 'weekly';

export function App() {
  const [vehicle, setVehicle] = useState<VehicleReference>(loadVehicleReference);
  const [liveRunning, setLiveRunning] = useState(false);
  useEffect(() => {
    try { localStorage.setItem('laneguard-vehicle', JSON.stringify(vehicle)); } catch { /* storage unavailable */ }
  }, [vehicle]);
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
    const load = async () => {
      void fetchModelInfo().then((info) => {
        if (mounted) setModelInfo(info);
      }).catch(() => { /* Keep the dashboard usable if optional model metadata is unavailable. */ });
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
    void load();
    const retry = window.setInterval(() => void load(), 15000);
    return () => {
      window.clearInterval(retry);
      mounted = false;
    };
  }, []);

  return (
    <>
      <div className="ambient-road" aria-hidden="true"><CityRoad /></div>
      <div className="app-shell" aria-hidden={introVisible} inert={introVisible}>
      <header className="top-bar">
        <div className="brand-block">
          <span className="brand-monogram" aria-hidden="true">LG</span>
          <div>
            <p className="eyebrow">DRIVER CONSOLE / LANE TELEMETRY</p>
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
        <div className="header-road" aria-hidden="true"><CityRoad /></div>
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

      <aside className="dashboard-sidebar">
      <nav className="tab-nav gear-selector" data-active={activeTab} aria-label="Application modes" role="tablist">
        <button type="button" role="tab" id="tab-live" aria-label="Mode A: Live Camera" aria-controls="panel-live" aria-selected={activeTab === 'live'} className={`tab-btn ${activeTab === 'live' ? 'is-active' : ''}`} onClick={() => setActiveTab('live')}>
          <NavIcon name="camera" /><span><small>MODE A</small>Live camera</span>
        </button>
        <button type="button" role="tab" id="tab-upload" aria-label="Mode B: Video Upload & Report" aria-controls="panel-upload" aria-selected={activeTab === 'upload'} className={`tab-btn ${activeTab === 'upload' ? 'is-active' : ''}`} onClick={() => setActiveTab('upload')}>
          <NavIcon name="upload" /><span><small>MODE B</small>Video analysis</span>
        </button>
        <button type="button" role="tab" id="tab-weekly" aria-label="Mode C: Weekly Performance" aria-controls="panel-weekly" aria-selected={activeTab === 'weekly'} className={`tab-btn ${activeTab === 'weekly' ? 'is-active' : ''}`} onClick={() => setActiveTab('weekly')}>
          <NavIcon name="chart" /><span><small>MODE C</small>Weekly performance</span>
        </button>
      </nav>
      <fieldset className="vehicle-reference" disabled={liveRunning}>
        <legend>Vehicle reference</legend>
        <label>Drive side <select value={vehicle.drive_side} onChange={e => setVehicle({ ...vehicle, drive_side: e.target.value as VehicleReference['drive_side'] })}>
          <option value="LHD">Left-hand drive</option><option value="RHD">Right-hand drive</option>
        </select></label>
        <label>Image reference X <input type="number" min="0.01" max="0.99" step="0.01" value={vehicle.reference_x_ratio}
          onChange={e => { const x = Number(e.target.value); if (x > 0 && x < 1) setVehicle({ ...vehicle, reference_x_ratio: x }); }} /></label>
        <label>Image reference Y <input type="number" min="0.01" max="0.99" step="0.01" value={vehicle.reference_y_ratio}
          onChange={e => { const y = Number(e.target.value); if (y > 0 && y < 1) setVehicle({ ...vehicle, reference_y_ratio: y }); }} /></label>
        <small>Image ratios are approximate until calibrated. Drive side does not reverse lane boundaries.</small>
      </fieldset>
      </aside>

      <main className="main-content" id={`panel-${activeTab}`} role="tabpanel" aria-labelledby={`tab-${activeTab}`} tabIndex={0}>
        {activeTab === 'live' && <LiveCameraPanel vehicle={vehicle} onRunningChange={setLiveRunning} />}
        {activeTab === 'upload' && <VideoUploadPanel vehicle={vehicle} />}
        {activeTab === 'weekly' && <WeeklyPerformance />}
      </main>
      </div>
      {introVisible && <LaneGuardIntro onSkip={finishIntro} />}
    </>
  );
}

function loadVehicleReference(): VehicleReference {
  const fallback: VehicleReference = { drive_side: 'LHD', reference_x_ratio: .5, reference_y_ratio: .75 };
  try {
    const value = JSON.parse(localStorage.getItem('laneguard-vehicle') || 'null');
    if (value && ['RHD', 'LHD'].includes(value.drive_side) && value.reference_x_ratio > 0 && value.reference_x_ratio < 1
      && value.reference_y_ratio > 0 && value.reference_y_ratio < 1) return value;
  } catch { /* storage unavailable or invalid */ }
  return fallback;
}

function NavIcon({ name }: { name: 'camera' | 'upload' | 'chart' }) {
  const common = { width: 20, height: 20, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true as const };
  if (name === 'camera') return <svg {...common}><path d="M4 7.5h3l1.5-2h7l1.5 2h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></svg>;
  if (name === 'upload') return <svg {...common}><path d="M12 15V4m0 0L8 8m4-4 4 4" /><path d="M5 14v5h14v-5" /></svg>;
  return <svg {...common}><path d="M4 20h16M7 16v-5M12 16V5M17 16V8" /></svg>;
}

export default App;
