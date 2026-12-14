import { render, screen, waitFor } from '@testing-library/react';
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
    vi.restoreAllMocks();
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
          return new Response(
            JSON.stringify({
              name: 'UFLDv2-ResNet18',
              version: '0.2.0',
              dataset: 'TuSimple',
              input_size: [288, 800],
              runtime: 'pytorch-cuda',
              metrics: {
                tusimple_accuracy: 0.7196,
                tusimple_fp: 0.2132,
                tusimple_fn: 0.239,
                mask_f1: 0.5464,
              },
              limitations: ['Uncalibrated monocular offset'],
            }),
            { status: 200 },
          );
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

  it('renders backend health, non-autonomous disclaimer, and camera list', async () => {
    render(<App />);
    expect(screen.getByText(/does not control the vehicle/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId('backend-health')).toHaveTextContent('pytorch-cuda');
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

  it('handles video upload, progress, breach timeline, and model info tab', async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /Mode B: Video Upload/i }));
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

    await user.click(screen.getByRole('button', { name: /Model Info & Limits/i }));
    expect(screen.getByText('UFLDv2-ResNet18')).toBeInTheDocument();
    expect(screen.getByText('0.7196')).toBeInTheDocument();
  });
});
