import { useCallback, useEffect, useRef, useState } from 'react';
import { DEFAULT_LIVE_FPS, getLiveWsUrl } from '../api/client';
import type { LiveFrameRequest, LiveResultMessage, LiveServerMessage, VehicleReference } from '../api/types';
import { LaneStatusBadge } from './LaneStatusBadge';
import { OffsetGauge } from './OffsetGauge';

interface CameraDevice {
  deviceId: string;
  label: string;
}

type ConnectionState = 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'error';

export function LiveCameraPanel({ vehicle, onRunningChange }: { vehicle: VehicleReference; onRunningChange?: (running: boolean) => void }) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const timerRef = useRef<number | null>(null);
  const inFlightRef = useRef(false);
  const seqRef = useRef(0);
  const runningRef = useRef(false);

  const [cameras, setCameras] = useState<CameraDevice[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');
  const [targetFps, setTargetFps] = useState<number>(DEFAULT_LIVE_FPS);
  const [isRunning, setIsRunning] = useState(false);
  useEffect(() => {
    onRunningChange?.(isRunning);
    return () => onRunningChange?.(false);
  }, [isRunning, onRunningChange]);
  const [connState, setConnState] = useState<ConnectionState>('idle');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [latestResult, setLatestResult] = useState<LiveResultMessage | null>(null);

  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const videoInputs = devices
        .filter((d) => d.kind === 'videoinput')
        .map((d, idx) => ({
          deviceId: d.deviceId,
          label: d.label || `Camera ${idx + 1} (${d.deviceId.slice(0, 6)})`,
        }));
      setCameras(videoInputs);
      if (videoInputs.length > 0 && !selectedDeviceId) {
        setSelectedDeviceId(videoInputs[0].deviceId);
      }
    } catch {
      // ignore enumeration errors until permission is granted
    }
  }, [selectedDeviceId]);

  useEffect(() => {
    void refreshDevices();
  }, [refreshDevices]);

  const stopSession = useCallback(() => {
    runningRef.current = false;
    setIsRunning(false);
    inFlightRef.current = false;

    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.onclose = null;
      wsRef.current.close();
      wsRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setConnState('idle');
  }, []);

  useEffect(() => stopSession, [stopSession]);

  const sendNextFrame = useCallback(() => {
    const ws = wsRef.current;
    const video = videoRef.current;
    if (
      !runningRef.current ||
      !ws ||
      ws.readyState !== WebSocket.OPEN ||
      !video ||
      video.readyState < 2 ||
      inFlightRef.current
    ) {
      return;
    }

    const scale = Math.min(1, 640 / Math.max(video.videoWidth || 640, video.videoHeight || 360));
    const width = Math.max(1, Math.round((video.videoWidth || 640) * scale));
    const height = Math.max(1, Math.round((video.videoHeight || 360) * scale));
    let canvas = captureCanvasRef.current;
    if (!canvas) {
      canvas = document.createElement('canvas');
      captureCanvasRef.current = canvas;
    }
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.drawImage(video, 0, 0, width, height);
    const dataUrl = canvas.toDataURL('image/jpeg', 0.8);
    const imageB64 = dataUrl.split(',')[1] || '';
    if (!imageB64) return;

    seqRef.current += 1;
    const activeCam = cameras.find((c) => c.deviceId === selectedDeviceId);
    const packet: LiveFrameRequest = {
      ...vehicle,
      type: 'frame',
      seq: seqRef.current,
      timestamp_ms: Date.now(),
      activity_timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
      camera_label: activeCam?.label || 'Forward Camera',
      width,
      height,
      image_b64: imageB64,
    };

    inFlightRef.current = true;
    ws.send(JSON.stringify(packet));
  }, [cameras, selectedDeviceId, vehicle]);

  const connectWebSocket = useCallback(() => {
    setConnState('connecting');
    const ws = new WebSocket(getLiveWsUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      if (!runningRef.current) {
        ws.close();
        return;
      }
      setConnState('connected');
      setErrorMsg(null);
      inFlightRef.current = false;
    };

    ws.onmessage = (event) => {
      inFlightRef.current = false;
      try {
        const msg = JSON.parse(event.data) as LiveServerMessage;
        if (msg.type === 'error') {
          setErrorMsg(msg.error || msg.detail || 'Backend returned a live inference error.');
          return;
        }
        setLatestResult(msg);
      } catch {
        setErrorMsg('Received malformed JSON from live inference WebSocket.');
      }
    };

    ws.onerror = () => {
      inFlightRef.current = false;
      setConnState('error');
      setErrorMsg('WebSocket connection error. Verify backend is running on port 8000.');
    };

    ws.onclose = () => {
      inFlightRef.current = false;
      if (runningRef.current) {
        setConnState('reconnecting');
      }
    };
  }, []);

  const startSession = useCallback(async () => {
    setErrorMsg(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setErrorMsg('Browser camera API (getUserMedia) is not available in this context.');
      return;
    }

    try {
      const constraints: MediaStreamConstraints = {
        video: selectedDeviceId
          ? { deviceId: { exact: selectedDeviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      };
      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      streamRef.current = stream;

      const track = stream.getVideoTracks()[0];
      if (track) {
        track.onended = () => {
          setErrorMsg('Camera disconnected during active session.');
          stopSession();
        };
      }

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      await refreshDevices();
      runningRef.current = true;
      setIsRunning(true);
      connectWebSocket();

      const intervalMs = Math.max(50, Math.round(1000 / Math.max(1, targetFps)));
      timerRef.current = window.setInterval(sendNextFrame, intervalMs);
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : 'Camera permission denied or device unavailable.';
      setErrorMsg(`Unable to access camera: ${msg}`);
      stopSession();
    }
  }, [connectWebSocket, refreshDevices, selectedDeviceId, sendNextFrame, stopSession, targetFps]);

  const handleReconnect = useCallback(() => {
    if (!runningRef.current) return;
    if (wsRef.current) {
      wsRef.current.onclose = null;
      wsRef.current.close();
    }
    connectWebSocket();
  }, [connectWebSocket]);

  const status = latestResult?.status ?? 'UNAVAILABLE';

  return (
    <section className="panel" aria-label="Live Camera Lane Monitoring">
      <div className="panel-header">
        <div>
          <h2>Mode A — Live Camera Detection</h2>
          <p className="muted">
            Supports built-in and external USB cameras (forward-facing road view). Single-in-flight
            WebSocket streaming prevents frame queue buildup.
          </p>
        </div>
        <div className="controls-row">
          <label className="field-inline">
            <span>Camera</span>
            <select
              aria-label="Camera device"
              value={selectedDeviceId}
              disabled={isRunning}
              onChange={(e) => setSelectedDeviceId(e.target.value)}
            >
              {cameras.length === 0 ? (
                <option value="">Default Camera (grant permission)</option>
              ) : (
                cameras.map((cam) => (
                  <option key={cam.deviceId} value={cam.deviceId}>
                    {cam.label}
                  </option>
                ))
              )}
            </select>
          </label>
          <label className="field-inline">
            <span>Target FPS</span>
            <select
              aria-label="Target capture FPS"
              value={targetFps}
              disabled={isRunning}
              onChange={(e) => setTargetFps(Number(e.target.value))}
            >
              <option value={5}>5 FPS</option>
              <option value={10}>10 FPS</option>
              <option value={15}>15 FPS</option>
            </select>
          </label>
          {!isRunning ? (
            <button type="button" className="btn btn-primary" onClick={() => void startSession()}>
              Start Live Detection
            </button>
          ) : (
            <>
              <button type="button" className="btn btn-danger" onClick={stopSession}>
                Stop
              </button>
              {connState === 'reconnecting' || connState === 'error' ? (
                <button type="button" className="btn btn-secondary" onClick={handleReconnect}>
                  Reconnect WS
                </button>
              ) : null}
            </>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="alert alert-error" role="alert">
          {errorMsg}
        </div>
      )}

      <div className="live-grid">
        <div className="video-stage">
          <video ref={videoRef} className="hidden-video" muted playsInline />
          {latestResult?.annotated_b64 ? (
            <img
              src={`data:image/jpeg;base64,${latestResult.annotated_b64}`}
              alt="Backend annotated live camera feed"
              className="annotated-frame"
            />
          ) : (
            <div className="empty-stage">
              <p>
                {isRunning
                  ? `Waiting for backend frame (${connState})...`
                  : 'Select a camera and click "Start Live Detection" to stream frames to /ws/live.'}
              </p>
            </div>
          )}
        </div>

        <aside className="metrics-sidebar">
          <div className="metric-card">
            <span className="metric-label">Lane Status</span>
            <LaneStatusBadge status={status} />
            <p className="muted small">Visibility: {latestResult?.lane_visibility ?? 'UNAVAILABLE'}</p>
            {!latestResult?.analysis_available && latestResult?.unavailability_reason && (
              <p className="muted small">Lane keeping unavailable: {latestResult.unavailability_reason.replaceAll('_', ' ')}</p>
            )}
            {latestResult?.lane_visibility === 'LANE_MARKINGS_NOT_VISIBLE' && (
              <p className="muted small">This describes detector output only; it does not confirm that road markings are absent.</p>
            )}
          </div>

          <div className="metric-card">
            <span className="metric-label">Lane Visibility</span>
            <strong className="metric-value">
              {formatLaneVisibility(latestResult?.lane_visibility_state ?? (status === 'UNAVAILABLE' ? 'UNAVAILABLE' : 'LANES_VISIBLE'))}
            </strong>
            <p className="muted small">
              {latestResult?.uncertainty_reasons?.join(', ') || (latestResult?.analysis_available === false ? 'Lane keeping unavailable' : 'Based on detector output')}
            </p>
          </div>

          <div className="metric-card">
            <span className="metric-label">Boundary Confidence</span>
            <strong className="metric-value">
              {latestResult?.lane_confidence_left != null && latestResult.lane_confidence_right != null
                ? `L ${Math.round(latestResult.lane_confidence_left * 100)}% · R ${Math.round(latestResult.lane_confidence_right * 100)}%`
                : 'Unavailable'}
            </strong>
          </div>

          <div className="metric-card">
            <span className="metric-label">Road Scene Context</span>
            <strong className="metric-value">
              {latestResult?.road_scene_analysis_available
                ? latestResult.road_environment_category ?? 'Unknown'
                : 'Not configured'}
            </strong>
            <p className="muted small">Infrastructure and vegetation classification requires a separately trained scene model.</p>
          </div>

          <OffsetGauge
            normalizedOffset={latestResult?.normalized_offset ?? null}
            status={status}
          />

          <div className="stats-grid-2">
            <div className="metric-card">
              <span className="metric-label">Measured FPS</span>
              <strong className="metric-value">
                {latestResult ? `${latestResult.measured_fps.toFixed(1)} FPS` : '—'}
              </strong>
            </div>
            <div className="metric-card">
              <span className="metric-label">Latency</span>
              <strong className="metric-value">
                {latestResult ? `${latestResult.latency_ms.toFixed(1)} ms` : '—'}
              </strong>
            </div>
            <div className="metric-card">
              <span className="metric-label">Breach Events</span>
              <strong className="metric-value">
                {latestResult ? latestResult.breach_count : 0}
              </strong>
            </div>
            <div className="metric-card">
              <span className="metric-label">WebSocket</span>
              <strong className="metric-value">{connState}</strong>
            </div>
          </div>

          <div className="metric-card">
            <span className="metric-label">Detected Geometry</span>
            <p className="muted small">
              Left points: {latestResult?.left_lane?.length ?? 0} | Right points:{' '}
              {latestResult?.right_lane?.length ?? 0} | Lane center X:{' '}
              {latestResult?.lane_center_x != null
                ? `${latestResult.lane_center_x.toFixed(1)} px`
                : 'UNAVAILABLE'}
              <br />Left confidence: {latestResult?.left_lane_confidence?.toFixed(2) ?? '—'} | Right confidence: {latestResult?.right_lane_confidence?.toFixed(2) ?? '—'}
            </p>
          </div>
          <div className="metric-card">
            <span className="metric-label">Infrastructure</span>
            <p className="muted small">
              {latestResult?.infrastructure?.classification ?? 'NOT_EVALUATED'} — current lane model does not classify dividers, vegetation or barriers.
            </p>
          </div>
          <div className="metric-card">
            <span className="metric-label">Road Environment</span>
            <p className="muted small">{latestResult?.environment_category ?? 'UNKNOWN'} — scene classification is not configured.</p>
          </div>
        </aside>
      </div>
    </section>
  );
}

function formatLaneVisibility(state: string): string {
  return state.replaceAll('_', ' ').toLowerCase().replace(/\b\w/g, (letter) => letter.toUpperCase());
}
