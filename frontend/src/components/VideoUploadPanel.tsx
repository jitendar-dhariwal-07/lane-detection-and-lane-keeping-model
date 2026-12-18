import { useEffect, useRef, useState } from 'react';
import {
  fetchSessionReport,
  fetchSessionStatus,
  getSessionCsvUrl,
  getSessionVideoUrl,
  uploadVideoForAnalysis,
  validateVideoFile,
} from '../api/client';
import type { SessionReportResponse, SessionStatusResponse } from '../api/types';
import { AnalysisPlayback } from './AnalysisPlayback';

export function VideoUploadPanel() {
  const pollTimerRef = useRef<number | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [sessionStatus, setSessionStatus] = useState<SessionStatusResponse | null>(null);
  const [report, setReport] = useState<SessionReportResponse | null>(null);
  const [fileMetadata, setFileMetadata] = useState<{ duration: number; width: number; height: number } | null>(null);

  const clearPoller = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => clearPoller, []);

  useEffect(() => {
    if (!selectedFile || typeof URL.createObjectURL !== 'function') return;
    const url = URL.createObjectURL(selectedFile);
    const probe = document.createElement('video');
    probe.preload = 'metadata';
    probe.onloadedmetadata = () => setFileMetadata({ duration: probe.duration, width: probe.videoWidth, height: probe.videoHeight });
    probe.onerror = () => setFileMetadata(null);
    probe.src = url;
    return () => URL.revokeObjectURL(url);
  }, [selectedFile]);

  const handleFileChange = (file: File | null) => {
    clearPoller();
    setReport(null);
    setSessionStatus(null);
    setFileMetadata(null);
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
      const created = await uploadVideoForAnalysis(selectedFile);
      setSessionStatus({
        session_id: created.session_id,
        status: created.status,
        progress_pct: 0,
        frames_processed: 0,
        total_frames: 0,
        error: null,
      });

      let pollActive = true;
      let polling = false;
      const pollOnce = async () => {
        if (!pollActive || polling) return;
        polling = true;
        try {
          const status = await fetchSessionStatus(created.session_id);
          setSessionStatus(status);
          if (status.status === 'completed') {
            pollActive = false;
            clearPoller();
            const fullReport = await fetchSessionReport(created.session_id);
            setReport(fullReport);
          } else if (status.status === 'failed') {
            pollActive = false;
            clearPoller();
            setValidationError(status.error || 'Video analysis failed on the backend.');
          }
        } catch (pollErr) {
          pollActive = false;
          clearPoller();
          setValidationError(
            pollErr instanceof Error ? pollErr.message : 'Failed to poll session progress.',
          );
        } finally {
          polling = false;
        }
      };

      pollTimerRef.current = window.setInterval(() => {
        void pollOnce();
      }, 1000);
      await pollOnce();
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
    <section className="video-analysis-page" aria-label="Uploaded Video Lane Analysis">
      <div className="analysis-page-heading">
        <div>
          <p className="eyebrow">MODE B / DRIVE REVIEW</p>
          <h2>Video analysis</h2>
          <p className="muted">
            Review synchronized original footage and frame-based lane evidence from the LaneGuard model.
          </p>
        </div>
        {report && <div className="report-actions">
          <button type="button" className="btn btn-secondary" onClick={downloadJsonReport}>Download JSON</button>
          <a className="btn btn-secondary" href={getSessionCsvUrl(report.session_id)} download={`${report.session_id}_breaches.csv`}>Download CSV</a>
        </div>}
      </div>

      {!report && <div className="upload-dock">
        <div className="upload-copy">
          <strong>Choose a drive recording</strong>
          <span className="muted small">MP4, AVI, MOV or WebM · up to 200 MB · any frame dimensions</span>
        </div>
        <input
          type="file"
          aria-label="Upload driving video"
          accept=".mp4,.avi,.mov,.webm,video/*"
          onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
        />
        {selectedFile && <div className="selected-video-meta">
          <strong>{selectedFile.name}</strong>
          <span>{fileMetadata ? `${formatDuration(fileMetadata.duration)} · ${fileMetadata.width} × ${fileMetadata.height}` : 'Reading video metadata…'}</span>
          <span>{(selectedFile.size / (1024 * 1024)).toFixed(1)} MB</span>
        </div>}
        <button
          type="button"
          className="btn btn-primary"
          disabled={!selectedFile || Boolean(validationError) || isUploading || sessionStatus?.status === 'queued' || sessionStatus?.status === 'processing'}
          onClick={() => void startAnalysis()}
        >
          {isUploading ? 'Uploading…' : sessionStatus?.status === 'processing' || sessionStatus?.status === 'queued' ? 'Analyzing…' : 'Analyze video'}
        </button>
      </div>}

      {validationError && (
        <div className="alert alert-error" role="alert">
          {validationError}
        </div>
      )}

      {sessionStatus && (
        <div className="analysis-progress" data-testid="session-progress">
          <div className="progress-header">
            <span>
              {sessionStatus.status === 'queued' || sessionStatus.status === 'processing' ? 'Analyzing uploaded drive' : `Analysis ${sessionStatus.status}`}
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
          <div className="report-masthead">
            <div><span className="eyebrow">DRIVE REPORT</span><h3>{selectedFile?.name ?? `Session ${report.session_id}`}</h3></div>
            <div className="report-actions">
              <button type="button" className="btn btn-quiet" onClick={() => { setReport(null); setSessionStatus(null); setSelectedFile(null); }}>Analyze another drive</button>
              <a className="btn btn-secondary" href={getSessionVideoUrl(report.annotated_video_url)} download={`${report.session_id}_annotated.mp4`}>Download analyzed video</a>
            </div>
          </div>
          <AnalysisPlayback report={report} />
          <div className="metric-strip" aria-label="Video analysis summary">
            <Metric label="Lane keeping" value={report.lane_keeping_pct == null ? 'Unavailable' : `${report.lane_keeping_pct.toFixed(1)}%`} />
            <Metric label="Duration / frames" value={`${formatDuration(report.duration_sec)} · ${report.total_frames.toLocaleString()}`} />
            <Metric label="Reliable lane frames" value={`${report.frames_valid_lanes.toLocaleString()} / ${report.total_frames.toLocaleString()}`} />
            <Metric label="Time in / outside" value={report.time_in_lane_sec == null || report.time_outside_lane_sec == null ? 'Unavailable' : `${formatDuration(report.time_in_lane_sec)} / ${formatDuration(report.time_outside_lane_sec)}`} />
            <Metric label="Avg. lane offset" value={report.average_lane_offset == null ? 'Unavailable' : report.average_lane_offset.toFixed(3)} />
            <Metric label="Departure events" value={String(report.breach_count)} />
          </div>
          <details className="analysis-details">
            <summary>Detection coverage, confidence and model limitations</summary>
            <div className="details-grid">
              <div><strong>Lane visibility counts</strong><p className="muted small">{Object.entries(report.lane_visibility_counts ?? {}).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`).join(' · ') || 'No visibility data'}</p></div>
              <div><strong>Boundary confidence (mean)</strong><p className="muted small">Left {report.average_left_lane_confidence?.toFixed(2) ?? 'Unavailable'} · Right {report.average_right_lane_confidence?.toFixed(2) ?? 'Unavailable'}</p></div>
              <div><strong>Unavailable reasons</strong><p className="muted small">{Object.entries(report.unavailability_reason_counts ?? {}).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`).join(' · ') || 'None reported'}</p></div>
              <div><strong>Road context</strong><p className="muted small">{report.infrastructure?.reason ?? 'Infrastructure classification is not configured.'} Road environment: {report.environment_category ?? 'UNKNOWN'}.</p></div>
              {report.supplementary_mask_validation_by_condition && Object.keys(report.supplementary_mask_validation_by_condition).length > 0 && (
                <div className="details-wide"><strong>Checkpoint validation by condition</strong><p className="muted small">Validation metrics are model-level results, not measurements from this uploaded drive.</p>
                  {Object.entries(report.supplementary_mask_validation_by_condition).map(([condition, metrics]) => <p className="muted small" key={condition}><strong>{condition.replaceAll('_', ' ')}</strong>: {Object.entries(metrics).filter(([, value]) => typeof value === 'number').map(([metric, value]) => `${metric} ${(value as number).toFixed(3)}`).join(' · ')}</p>)}
                </div>
              )}
            </div>
          </details>
        </div>
      )}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="summary-metric"><span className="metric-label">{label}</span><strong>{value}</strong></div>;
}

function formatDuration(seconds: number) {
  const value = Math.max(0, Math.floor(seconds));
  return `${Math.floor(value / 60)}:${String(value % 60).padStart(2, '0')}`;
}
