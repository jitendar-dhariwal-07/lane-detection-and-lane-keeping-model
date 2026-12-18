import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { validateVideoFile } from './api/client';

describe('validateVideoFile', () => {
  it('accepts supported video extensions within size limit', () => {
    const file = new File([new Uint8Array(1024)], 'drive.mp4', { type: 'video/mp4' });
    expect(validateVideoFile(file)).toBeNull();
  });

  it('rejects unsupported extensions', () => {
    const file = new File([new Uint8Array(1024)], 'notes.txt', { type: 'text/plain' });
    expect(validateVideoFile(file)).toMatch(/Unsupported file format/i);
  });

  it('rejects empty files', () => {
    const file = new File([], 'empty.mp4', { type: 'video/mp4' });
    expect(validateVideoFile(file)).toMatch(/empty/i);
  });
});

describe('App UI (mocked API & camera)', () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.sessionStorage.clear();
    window.sessionStorage.setItem('laneguard-intro-seen', 'true');
    vi.stubGlobal('matchMedia', vi.fn((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(() => true),
    })));
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/health')) {
          return new Response(
            JSON.stringify({
              status: 'ok',
              model_loaded: true,
              runtime: 'pytorch-cuda',
              device: 'NVIDIA Quadro T2000',
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/model/info')) {
          return new Response(JSON.stringify({
            dataset: 'TuSimple',
            training_domains: ['TuSimple highway'],
            adaptation_status: 'baseline_only',
            evaluation_by_dataset: {
              TuSimple: { status: 'evaluated', metrics: { accuracy: 0.7196 } },
              IndianRoads: { status: 'not_evaluated', metrics: null },
            },
          }), { status: 200 });
        }
        if (url.endsWith('/api/infer/image')) {
          return new Response(JSON.stringify({ status: 'MAINTAINING', lane_visibility: 'LANES_VISIBLE',
            analysis_available: true, unavailability_reason: null, normalized_offset: .12,
            confidence: .9, latency_ms: 12.4, annotated_b64: 'aW1hZ2U=', lanes: [], geometry: {},
            observation_scope: 'single_frame', environment_category: 'UNKNOWN', infrastructure: { classification: 'NOT_EVALUATED', confidence: null, warnings: [] },
            lane_confidences: {}, left_lane_confidence: .9, right_lane_confidence: .88, breach_events: [],
            lane_keeping: { status: 'MAINTAINING', normalized_offset: .12 } }), { status: 200 });
        }
        if (url.endsWith('/api/videos/analyze')) {
          return new Response(
            JSON.stringify({
              session_id: 'sess_ui_test',
              status: 'queued',
              filename: 'sample.mp4',
            }),
            { status: 202 },
          );
        }
        if (url.endsWith('/api/sessions/sess_ui_test')) {
          return new Response(
            JSON.stringify({
              session_id: 'sess_ui_test',
              status: 'completed',
              progress_pct: 100,
              frames_processed: 20,
              total_frames: 20,
              error: null,
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/sessions/sess_ui_test/report')) {
          return new Response(
            JSON.stringify({
              session_id: 'sess_ui_test',
              duration_sec: 2.0,
              fps: 10.0,
              total_frames: 20,
              frames_valid_lanes: 20,
              lane_keeping_pct: 85.0,
              time_in_lane_sec: 1.7,
              time_outside_lane_sec: 0.3,
              breach_count: 1,
              average_lane_offset: 0.12,
              average_left_lane_confidence: 0.9,
              average_right_lane_confidence: 0.88,
              original_video_url: '/api/sessions/sess_ui_test/original-video',
              timeline: [
                { type: 'SAFE', status: 'MAINTAINING', lane_visibility: 'LANES_VISIBLE', start_frame: 0, end_frame: 9, start_sec: 0, end_sec: .9 },
                { type: 'BREACH', status: 'BREACH_LEFT', lane_visibility: 'LANES_VISIBLE', start_frame: 10, end_frame: 13, start_sec: 1, end_sec: 1.3 },
              ],
              breach_events: [
                {
                  event_id: 1,
                  direction: 'LEFT',
                  start_frame: 10,
                  end_frame: 13,
                  start_sec: 1.0,
                  end_sec: 1.3,
                  duration_sec: 0.3,
                  peak_offset: -0.71,
                },
              ],
              annotated_video_url: '/api/sessions/sess_ui_test/video',
            }),
            { status: 200 },
          );
        }
        if (url.includes('/api/sessions/sess_ui_test/frames?')) {
          return new Response(JSON.stringify({
            session_id: 'sess_ui_test', start_frame: 0, total_frames: 20,
            frames: [{ frame: 10, timestamp_sec: 1, status: 'BREACH_LEFT', lane_visibility: 'LANES_VISIBLE',
              analysis_available: true, unavailability_reason: null, normalized_offset: -.71,
              confidence: .9, left_lane_confidence: .91, right_lane_confidence: .89,
              left_lane: [[100, 100], [100, 200]], right_lane: [[280, 100], [280, 200]],
              lane_center_x: 190, reference_y: 200, latency_ms: 4 }],
          }), { status: 200 });
        }
        return new Response('Not found', { status: 404 });
      }),
    );

    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        enumerateDevices: vi.fn(async () => [
          { kind: 'videoinput', deviceId: 'builtin-1', label: 'Integrated Webcam' },
          { kind: 'videoinput', deviceId: 'usb-2', label: 'External USB Dashcam' },
        ]),
        getUserMedia: vi.fn(async () => {
          throw new Error('Permission denied');
        }),
      },
    });
  });

  it('renders product header, backend health, and camera list', async () => {
    render(<App />);
    expect(screen.getByText(/does not control the vehicle/i)).toBeInTheDocument();
    expect(screen.queryByText(/APSI Project 3/i)).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('LaneGuard');
    expect(screen.getByRole('heading', { level: 1 }).querySelector('.hero-highlight')).toHaveTextContent('Guard');
    expect(screen.getAllByRole('tab')).toHaveLength(3);
    expect(screen.queryByRole('tab', { name: /Model.*Limits|Reference/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Backend Work and Prototype|Documented Limitations/i)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId('backend-health')).toHaveTextContent('pytorch-cuda');
      expect(screen.getByRole('note')).toHaveTextContent('TuSimple highway');
      expect(screen.getByRole('note')).toHaveTextContent('IndianRoads: not evaluated');
    });
    expect(screen.getByRole('option', { name: 'External USB Dashcam' })).toBeInTheDocument();
    expect(screen.getByTestId('lane-status-badge')).toHaveTextContent(
      'Lane Detection Unavailable',
    );
  });

  it('displays camera permission error cleanly', async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole('button', { name: /Start Live Detection/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Permission denied/i);
    });
  });

  it('handles video upload, progress, and breach timeline', async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('tab', { name: /Mode B: Video Upload/i }));
    expect(document.querySelector('.gear-console')).toHaveClass('gear-console--upload');
    const fileInput = screen.getByLabelText(/Upload driving video/i);
    const validFile = new File([new Uint8Array(512)], 'sample.mp4', { type: 'video/mp4' });
    await user.upload(fileInput, validFile);
    await user.click(screen.getByRole('button', { name: /Analyze Video/i }));

    await waitFor(() => {
      expect(screen.getByTestId('session-report')).toBeInTheDocument();
    });
    expect(screen.getByText(/85\.0%/)).toBeInTheDocument();
    expect(screen.getByText(/Event #1 — LEFT/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Download CSV/i })).toHaveAttribute(
      'href',
      expect.stringContaining('/api/sessions/sess_ui_test/report.csv'),
    );
    expect(screen.getByRole('link', { name: /Download analyzed video/i })).toHaveAttribute(
      'href',
      expect.stringContaining('/api/sessions/sess_ui_test/video'),
    );
    expect(document.querySelectorAll('video')).toHaveLength(2);
    const analyzed = document.querySelectorAll('video')[1] as HTMLVideoElement;
    Object.defineProperty(analyzed, 'currentTime', { configurable: true, value: 1 });
    fireEvent.timeUpdate(analyzed);
    await waitFor(() => expect(screen.getByText('11 / 20')).toBeInTheDocument());
    fireEvent.error(document.querySelector('video') as HTMLVideoElement);
    expect(screen.getByRole('alert')).toHaveTextContent(/video or frame-analysis request failed/i);

  });

  it('analyzes and presents a still image using the existing inference endpoint', async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole('tab', { name: /Image analysis/i }));
    expect(document.querySelector('.gear-console')).toHaveClass('gear-console--image');
    await user.upload(screen.getByLabelText(/Upload road image/i), new File(['image'], 'road.jpg', { type: 'image/jpeg' }));
    await user.click(screen.getByRole('button', { name: /Analyze image/i }));
    expect(await screen.findByRole('region', { name: /Image analysis results/i })).toBeInTheDocument();
    expect(screen.getByText('0.120')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /lane detection overlay/i })).toBeInTheDocument();
  });

  it('plays the intro once, can skip it, and can replay without navigating away', async () => {
    window.sessionStorage.removeItem('laneguard-intro-seen');
    const user = userEvent.setup();
    render(<App />);

    expect(screen.getByRole('dialog', { name: /laneguard introduction/i })).toBeInTheDocument();
    expect(window.sessionStorage.getItem('laneguard-intro-seen')).toBe('true');
    await user.click(screen.getByRole('button', { name: /skip intro/i }));
    expect(screen.queryByRole('dialog', { name: /laneguard introduction/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /Mode B: Video Upload/i }));
    expect(screen.queryByRole('dialog', { name: /laneguard introduction/i })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /replay intro/i }));
    expect(screen.getByRole('dialog', { name: /laneguard introduction/i })).toBeInTheDocument();
  });

  it('skips the cinematic intro for reduced motion while keeping replay accessible', async () => {
    window.sessionStorage.removeItem('laneguard-intro-seen');
    vi.stubGlobal('matchMedia', vi.fn((query: string) => ({
      matches: query.includes('prefers-reduced-motion'), media: query, onchange: null,
      addEventListener: vi.fn(), removeEventListener: vi.fn(), addListener: vi.fn(),
      removeListener: vi.fn(), dispatchEvent: vi.fn(() => true),
    })));
    const user = userEvent.setup();
    render(<App />);
    expect(screen.queryByRole('dialog', { name: /laneguard introduction/i })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /replay intro/i }));
    expect(screen.queryByRole('dialog', { name: /laneguard introduction/i })).not.toBeInTheDocument();
  });
});
