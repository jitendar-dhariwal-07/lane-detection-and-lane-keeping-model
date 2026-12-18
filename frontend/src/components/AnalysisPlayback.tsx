import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchSessionFrames, getSessionVideoUrl } from '../api/client';
import type { FrameAnalysis, SessionReportResponse } from '../api/types';

export function AnalysisPlayback({ report }: { report: SessionReportResponse }) {
  const originalRef = useRef<HTMLVideoElement | null>(null);
  const analyzedRef = useRef<HTMLVideoElement | null>(null);
  const syncingRef = useRef(false);
  const currentTimeRef = useRef(0);
  const frameCacheRef = useRef(new Map<number, FrameAnalysis>());
  const frameLoadsRef = useRef(new Set<number>());
  const [playbackTime, setPlaybackTime] = useState(0);
  const [frame, setFrame] = useState<FrameAnalysis | null>(null);
  const [playbackError, setPlaybackError] = useState(false);

  useEffect(() => {
    frameCacheRef.current.clear();
    frameLoadsRef.current.clear();
    setPlaybackTime(0);
    setFrame(null);
    setPlaybackError(false);
  }, [report.session_id]);

  const seek = useCallback((seconds: number) => {
    const bounded = Math.max(0, Math.min(seconds, report.duration_sec));
    currentTimeRef.current = bounded;
    setPlaybackTime(bounded);
    for (const video of [originalRef.current, analyzedRef.current]) {
      const duration = video && Number.isFinite(video.duration) ? video.duration : bounded;
      if (video && Math.abs(video.currentTime - bounded) > 0.05) video.currentTime = Math.min(bounded, duration);
    }
  }, [report.duration_sec]);

  const updateFrame = useCallback((seconds: number) => {
    currentTimeRef.current = seconds;
    setPlaybackTime(seconds);
    const frameNumber = Math.min(report.total_frames - 1, Math.max(0, Math.floor(seconds * report.fps)));
    const cached = frameCacheRef.current.get(frameNumber);
    setFrame(cached ?? null);
    const blockStart = Math.floor(frameNumber / 300) * 300;
    if (frameNumber < 0 || frameCacheRef.current.has(frameNumber) || frameLoadsRef.current.has(blockStart)) return;
    frameLoadsRef.current.add(blockStart);
    void fetchSessionFrames(report.session_id, blockStart, 300).then((result) => {
      result.frames.forEach((item) => frameCacheRef.current.set(item.frame, item));
      setFrame(frameCacheRef.current.get(Math.min(report.total_frames - 1,
        Math.max(0, Math.floor(currentTimeRef.current * report.fps)))) ?? null);
    }).catch(() => setPlaybackError(true));
  }, [report.fps, report.session_id, report.total_frames]);

  const syncPlayback = (source: HTMLVideoElement, target: HTMLVideoElement | null) => {
    if (syncingRef.current || !target) return;
    syncingRef.current = true;
    if (Math.abs(target.currentTime - source.currentTime) > 0.12) {
      target.currentTime = Math.min(source.currentTime, Number.isFinite(target.duration) ? target.duration : source.currentTime);
    }
    if (!source.paused && target.paused) void target.play().catch(() => setPlaybackError(true));
    if (source.paused && !target.paused) target.pause();
    window.requestAnimationFrame(() => { syncingRef.current = false; });
  };

  const timeline = report.timeline ?? [];
  const status = frame?.status ?? 'UNAVAILABLE';
  const statusTone = !frame?.analysis_available ? 'uncertain' : status.startsWith('BREACH') ? 'breach' : 'safe';

  return (
    <section className="analysis-playback" aria-label="Synchronized driving video analysis">
      <div className="playback-heading">
        <div>
          <p className="eyebrow">ANALYZED DRIVE</p>
          <h3>Frame-by-frame lane evidence</h3>
        </div>
        <span className={`lane-state lane-state--${statusTone}`} aria-live="polite">
          {frame ? frame.status.replaceAll('_', ' ') : 'LOADING FRAME ANALYSIS'}
        </span>
      </div>

      <div className="video-comparison">
        {report.original_video_url && (
          <figure className="video-feed">
            <figcaption><span>ORIGINAL VIDEO</span><span>{formatTime(playbackTime)}</span></figcaption>
            <video
              ref={originalRef}
              controls
              preload="metadata"
              src={getSessionVideoUrl(report.original_video_url)}
              onTimeUpdate={(event) => {
                updateFrame(event.currentTarget.currentTime);
                syncPlayback(event.currentTarget, analyzedRef.current);
              }}
              onSeeking={(event) => {
                updateFrame(event.currentTarget.currentTime);
                syncPlayback(event.currentTarget, analyzedRef.current);
              }}
              onPlay={(event) => syncPlayback(event.currentTarget, analyzedRef.current)}
              onPause={(event) => syncPlayback(event.currentTarget, analyzedRef.current)}
              onError={() => setPlaybackError(true)}
            />
          </figure>
        )}
        <figure className="video-feed video-feed--analyzed">
          <figcaption><span>LANE ANALYSIS OVERLAY</span><span>{formatTime(playbackTime)} / {formatTime(report.duration_sec)}</span></figcaption>
          <video
            ref={analyzedRef}
            controls
            preload="metadata"
            src={getSessionVideoUrl(report.annotated_video_url)}
            onTimeUpdate={(event) => {
              updateFrame(event.currentTarget.currentTime);
              syncPlayback(event.currentTarget, originalRef.current);
            }}
            onSeeking={(event) => {
              updateFrame(event.currentTarget.currentTime);
              syncPlayback(event.currentTarget, originalRef.current);
            }}
            onPlay={(event) => syncPlayback(event.currentTarget, originalRef.current)}
            onPause={(event) => syncPlayback(event.currentTarget, originalRef.current)}
            onError={() => setPlaybackError(true)}
          />
        </figure>
      </div>

      {playbackError && (
        <div className="alert alert-error" role="alert">
          A video or frame-analysis request failed. Check the backend connection, then replay or reanalyze this drive.
        </div>
      )}

      <div className="frame-readout" aria-live="polite">
        <div><span className="metric-label">Frame</span><strong>{frame ? `${frame.frame + 1} / ${report.total_frames}` : '—'}</strong></div>
        <div><span className="metric-label">Lane visibility</span><strong>{frame?.lane_visibility.replaceAll('_', ' ') ?? 'Loading'}</strong></div>
        <div><span className="metric-label">Lane offset</span><strong>{frame?.normalized_offset == null ? 'Unavailable' : frame.normalized_offset.toFixed(3)}</strong></div>
        <div><span className="metric-label">Confidence</span><strong>{frame?.confidence == null ? 'Unavailable' : frame.confidence.toFixed(2)}</strong></div>
        <div><span className="metric-label">Left / right</span><strong>{formatConfidence(frame?.left_lane_confidence)} / {formatConfidence(frame?.right_lane_confidence)}</strong></div>
        {!frame?.analysis_available && frame?.unavailability_reason && (
          <p className="muted small frame-reason">Lane keeping unavailable: {frame.unavailability_reason.replaceAll('_', ' ')}. No boundaries are claimed for this frame.</p>
        )}
      </div>

      <div className="drive-timeline">
        <div className="timeline-heading"><h4>Drive timeline</h4><span>{formatTime(playbackTime)}</span></div>
        <div className="timeline-track" role="group" aria-label="Select an analysis interval">
          {timeline.map((segment, index) => {
            const left = report.duration_sec > 0 ? segment.start_sec / report.duration_sec * 100 : 0;
            const width = report.duration_sec > 0 ? Math.max(.15, (segment.end_sec - segment.start_sec) / report.duration_sec * 100) : 0;
            return (
              <button
                key={`${segment.start_frame}-${index}`}
                type="button"
                className={`timeline-segment timeline-segment--${segment.type.toLowerCase()}`}
                style={{ left: `${left}%`, width: `${Math.min(width, 100 - left)}%` }}
                aria-label={`${segment.type} from ${formatTime(segment.start_sec)} to ${formatTime(segment.end_sec)}`}
                title={`${segment.status.replaceAll('_', ' ')} · ${segment.lane_visibility.replaceAll('_', ' ')} · ${formatTime(segment.start_sec)}`}
                onClick={() => seek(segment.start_sec)}
              />
            );
          })}
          <span className="timeline-playhead" style={{ left: `${report.duration_sec ? playbackTime / report.duration_sec * 100 : 0}%` }} />
        </div>
        <div className="timeline-legend" aria-label="Timeline state legend">
          <span><i className="legend-dot legend-dot--safe" /> Reliable lane pair</span>
          <span><i className="legend-dot legend-dot--drifting" /> Drifting</span>
          <span><i className="legend-dot legend-dot--breach" /> Breach</span>
          <span><i className="legend-dot legend-dot--uncertain" /> Partial / unavailable</span>
        </div>
        {report.breach_events.length > 0 ? (
          <ol className="event-list">
            {report.breach_events.map((event) => (
              <li key={event.event_id}>
                <button type="button" className="event-jump" onClick={() => seek(event.start_sec)}>
                  <strong>Event #{event.event_id} — {event.direction}</strong>
                  <span>{formatTime(event.start_sec)}–{formatTime(event.end_sec)} · peak offset {event.peak_offset.toFixed(3)}</span>
                </button>
              </li>
            ))}
          </ol>
        ) : (
          <p className="muted small">{report.frames_valid_lanes === 0 ? 'No lane departures could be evaluated because reliable lane geometry was unavailable.' : 'No grouped lane departure events were detected.'}</p>
        )}
      </div>
    </section>
  );
}

function formatTime(seconds: number) {
  const value = Math.max(0, Math.floor(seconds));
  return `${Math.floor(value / 60)}:${String(value % 60).padStart(2, '0')}`;
}

function formatConfidence(value?: number | null) {
  return value == null ? '—' : value.toFixed(2);
}
