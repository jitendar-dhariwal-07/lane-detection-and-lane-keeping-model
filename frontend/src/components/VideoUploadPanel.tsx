import { useEffect, useRef, useState } from 'react';
import {
  fetchSessionReport,
  fetchSessionStatus,
  getSessionCsvUrl,
  getSessionVideoUrl,
  uploadVideoForAnalysis,
  validateVideoFile,
} from '../api/client';
import type { SessionReportResponse, SessionStatusResponse, VehicleReference } from '../api/types';

export function VideoUploadPanel({ vehicle }: { vehicle: VehicleReference }) {
  const pollTimerRef = useRef<number | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [sessionStatus, setSessionStatus] = useState<SessionStatusResponse | null>(null);
  const [report, setReport] = useState<SessionReportResponse | null>(null);
  const [videoView, setVideoView] = useState<'analysed' | 'original'>('analysed');

  const clearPoller = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => clearPoller, []);

  const handleFileChange = (file: File | null) => {
    setReport(null);
    setSessionStatus(null);
    if (!file) {
      setSelectedFile(null);
      setValidationError(null);
      return;
    }
    const err = validateVideoFile(file);
    setSelectedFile(file);
    setValidationError(err);
  };

  const startAnalysis = async () => {
    if (!selectedFile) return;
    const err = validateVideoFile(selectedFile);
    if (err) {
      setValidationError(err);
      return;
    }

    clearPoller();
    setValidationError(null);
    setReport(null);
    setIsUploading(true);

    try {
      const created = await uploadVideoForAnalysis(selectedFile, vehicle);
      setSessionStatus({
        session_id: created.session_id,
        status: created.status,
        progress_pct: 0,
        frames_processed: 0,
        total_frames: 0,
        error: null,
      });

      const pollOnce = async () => {
        try {
          const status = await fetchSessionStatus(created.session_id);
          setSessionStatus(status);
          if (status.status === 'completed') {
            clearPoller();
            const fullReport = await fetchSessionReport(created.session_id);
            setVideoView('analysed');
            setReport(fullReport);
          } else if (status.status === 'failed') {
            clearPoller();
            setValidationError(status.error || 'Video analysis failed on the backend.');
          }
        } catch (pollErr) {
          clearPoller();
          setValidationError(
            pollErr instanceof Error ? pollErr.message : 'Failed to poll session progress.',
          );
        }
      };

      await pollOnce();
      pollTimerRef.current = window.setInterval(() => {
        void pollOnce();
      }, 800);
    } catch (uploadErr) {
      setValidationError(
        uploadErr instanceof Error ? uploadErr.message : 'Video upload failed.',
      );
    } finally {
      setIsUploading(false);
    }
  };

  const downloadJsonReport = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${report.session_id}_report.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="panel" aria-label="Uploaded Video Lane Analysis">
      <div className="panel-header">
        <div>
          <h2>Mode B — Video Upload &amp; Learner Report</h2>
          <p className="muted">
            Upload a recorded driving video (.mp4, .avi, .mov, .webm, max 200 MB). Uses the exact
            same backend ML model and breach-grouping pipeline as Live Camera mode.
          </p>
        </div>
      </div>

      <div className="upload-box">
        <input
          type="file"
          aria-label="Upload driving video"
          accept=".mp4,.avi,.mov,.webm,video/*"
          onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
        />
        {selectedFile && (
          <p className="muted small">
            Selected: <strong>{selectedFile.name}</strong> (
            {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB)
          </p>
        )}
        <button
          type="button"
          className="btn btn-primary"
          disabled={!selectedFile || Boolean(validationError) || isUploading}
          onClick={() => void startAnalysis()}
        >
          {isUploading ? 'Uploading...' : 'Analyze Video'}
        </button>
      </div>

      {validationError && (
        <div className="alert alert-error" role="alert">
          {validationError}
        </div>
      )}

      {sessionStatus && (
        <div className="progress-card" data-testid="session-progress">
          <div className="progress-header">
            <span>
              Session: <code>{sessionStatus.session_id}</code> ({sessionStatus.status})
            </span>
            <span>
              {sessionStatus.frames_processed} / {sessionStatus.total_frames || '?'} frames (
              {sessionStatus.progress_pct.toFixed(1)}%)
            </span>
          </div>
          <progress max={100} value={sessionStatus.progress_pct} />
        </div>
      )}

      {report && (
        <div className="report-section" data-testid="session-report">
          <div className="stats-grid-4">
            <div className="metric-card">
              <span className="metric-label">Lane Keeping</span>
              <strong className="metric-value">
                {report.frames_valid_lanes > 0 && report.lane_keeping_pct != null
                  ? `${report.lane_keeping_pct.toFixed(1)}%`
                  : 'Unavailable'}
              </strong>
            </div>
            <div className="metric-card">
              <span className="metric-label">Breach Events</span>
              <strong className="metric-value">
                {report.frames_valid_lanes > 0 ? report.breach_count : 'Unavailable'}
              </strong>
            </div>
            <div className="metric-card">
              <span className="metric-label">Time In / Outside</span>
              <strong className="metric-value">
                {report.frames_valid_lanes === 0 || report.time_in_lane_sec == null || report.time_outside_lane_sec == null
                  ? 'Unavailable' : `${report.time_in_lane_sec.toFixed(1)}s / ${report.time_outside_lane_sec.toFixed(1)}s`}
              </strong>
            </div>
            <div className="metric-card">
              <span className="metric-label">Valid Lane Frames</span>
              <strong className="metric-value">
                {report.frames_valid_lanes} / {report.total_frames}
              </strong>
            </div>
          </div>

          {report.lane_visibility_counts && (
            <div className="metric-card">
              <span className="metric-label">Lane Visibility by Frame</span>
              <p className="muted small">
                {Object.entries(report.lane_visibility_counts)
                  .filter(([, count]) => (count ?? 0) > 0)
                  .map(([state, count]) => `${state.replaceAll('_', ' ')}: ${count}`)
                  .join(' · ') || 'No visibility states recorded'}
              </p>
              <p className="muted small">
                Road scene context: {report.road_scene_analysis_available ? 'available' : 'not configured'}
                {report.road_scene_unavailable_reason ? ` (${report.road_scene_unavailable_reason})` : ''}
              </p>
              <p className="muted small">Unavailable analysis frames: {report.total_frames - report.frames_valid_lanes}. Infrastructure: not evaluated by this model.</p>
              <p className="muted small">Lane visibility counts describe detector output, not verified road-scene labels.</p>
              {report.unavailability_reason_counts && Object.keys(report.unavailability_reason_counts).length > 0 && (
                <p className="muted small">Unavailable reasons: {Object.entries(report.unavailability_reason_counts).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`).join(' · ')}</p>
              )}
              <p className="muted small">Road environment: {report.environment_category ?? 'UNKNOWN'}.</p>
            </div>
          )}
          {report.supplementary_mask_validation_by_condition && Object.keys(report.supplementary_mask_validation_by_condition).length > 0 && (
            <div className="metric-card">
              <span className="metric-label">Checkpoint Validation by Condition</span>
              <p className="muted small">Validation metrics are model-level results, not measurements from this uploaded video.</p>
              {Object.entries(report.supplementary_mask_validation_by_condition).map(([condition, metrics]) => (
                <p className="muted small" key={condition}><strong>{condition.replaceAll('_', ' ')}</strong>: {Object.entries(metrics)
                  .filter(([, value]) => typeof value === 'number')
                  .map(([metric, value]) => `${metric} ${(value as number).toFixed(3)}`).join(' · ')}</p>
              ))}
            </div>
          )}

          <div className="report-grid">
            <div className="analysed-video-card">
              <div className="timeline-header">
                <div>
                  <h3>
                    {videoView === 'analysed'
                      ? 'Analysed Output — Lane Detection & Keeping Overlay'
                      : 'Original Uploaded Video'}
                  </h3>
                  <p className="muted small">
                    Green = In-Lane · Red = Lane Breach · Amber/Gray = Uncertain / Unavailable
                  </p>
                </div>
                <div className="controls-row">
                  {report.original_video_url && (
                    <>
                      <button
                        type="button"
                        className={`btn ${videoView === 'analysed' ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setVideoView('analysed')}
                      >
                        Analysed Video
                      </button>
                      <button
                        type="button"
                        className={`btn ${videoView === 'original' ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setVideoView('original')}
                      >
                        Original Video
                      </button>
                    </>
                  )}
                  <a
                    className="btn btn-secondary"
                    href={getSessionVideoUrl(report.annotated_video_url)}
                    download={`${report.session_id}_annotated.mp4`}
                  >
                    Download Analysed Video
                  </a>
                </div>
              </div>

              <div className="video-stage">
                <video
                  key={`${report.session_id}-${videoView}`}
                  controls
                  playsInline
                  preload="metadata"
                  data-testid="analysed-video-player"
                  className="annotated-frame"
                  src={getSessionVideoUrl(
                    videoView === 'original' && report.original_video_url
                      ? report.original_video_url
                      : report.annotated_video_url,
                  )}
                />
              </div>
            </div>

            <div className="timeline-panel">
              <div className="timeline-header">
                <h3>Breach Event Timeline</h3>
                <div className="controls-row">
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={downloadJsonReport}
                  >
                    Download JSON
                  </button>
                  <a
                    className="btn btn-secondary"
                    href={getSessionCsvUrl(report.session_id)}
                    download={`${report.session_id}_breaches.csv`}
                  >
                    Download CSV
                  </a>
                </div>
              </div>

              {report.duration_sec > 0 && (
                <div className="timeline-bar" aria-label="Breach timeline bar">
                  {report.breach_events.map((ev) => {
                    const leftPct = (ev.start_sec / report.duration_sec) * 100;
                    const widthPct = Math.max(
                      2,
                      ((ev.end_sec - ev.start_sec) / report.duration_sec) * 100,
                    );
                    return (
                      <div
                        key={ev.event_id}
                        className="timeline-breach-segment"
                        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        title={`Event #${ev.event_id} (${ev.direction}): ${ev.start_sec.toFixed(2)}s - ${ev.end_sec.toFixed(2)}s`}
                      />
                    );
                  })}
                </div>
              )}

              {report.breach_events.length === 0 ? (
                <p className="muted">{report.frames_valid_lanes === 0
                  ? 'No breach evaluation was possible because lane geometry was unavailable.'
                  : 'No grouped lane breach events detected in this session.'}</p>
              ) : (
                <ul className="event-list">
                  {report.breach_events.map((ev) => (
                    <li key={ev.event_id} className="event-card">
                      <div>
                        <strong>
                          Event #{ev.event_id} — {ev.direction}
                        </strong>
                        <p className="muted small">
                          {ev.start_sec.toFixed(2)}s → {ev.end_sec.toFixed(2)}s (frames{' '}
                          {ev.start_frame}–{ev.end_frame})
                        </p>
                      </div>
                      <div className="event-metrics">
                        <span>{ev.duration_sec.toFixed(2)}s</span>
                        <span className="muted small">Peak: {ev.peak_offset.toFixed(3)}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
