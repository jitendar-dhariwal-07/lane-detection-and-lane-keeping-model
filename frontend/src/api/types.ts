export type LaneStatus =
  | 'MAINTAINING'
  | 'DRIFTING_LEFT'
  | 'DRIFTING_RIGHT'
  | 'BREACH_LEFT'
  | 'BREACH_RIGHT'
  | 'UNAVAILABLE';

export interface HealthResponse {
  status: string;
  model_loaded: boolean;
  runtime: string;
  device: string;
}

export interface ModelInfoResponse {
  name: string;
  version: string;
  dataset: string;
  input_size: [number, number];
  runtime: string;
  metrics: {
    tusimple_accuracy: number | null;
    tusimple_fp: number | null;
    tusimple_fn: number | null;
    mask_f1: number | null;
  };
  limitations: string[];
}

export interface VideoAnalyzeResponse {
  session_id: string;
  status: string;
  filename: string;
}

export interface SessionStatusResponse {
  session_id: string;
  status: 'queued' | 'processing' | 'completed' | 'failed' | string;
  progress_pct: number;
  frames_processed: number;
  total_frames: number;
  error: string | null;
}

export interface BreachEvent {
  event_id: number;
  direction: 'LEFT' | 'RIGHT' | string;
  start_frame: number;
  end_frame: number;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  peak_offset: number;
}

export interface SessionReportResponse {
  session_id: string;
  duration_sec: number;
  fps: number;
  total_frames: number;
  frames_valid_lanes: number;
  lane_keeping_pct: number;
  time_in_lane_sec: number;
  time_outside_lane_sec: number;
  breach_count: number;
  breach_events: BreachEvent[];
  annotated_video_url: string;
}

export interface LiveFrameRequest {
  type: 'frame';
  seq: number;
  timestamp_ms: number;
  camera_label: string;
  width: number;
  height: number;
  image_b64: string;
}

export interface LiveResultMessage {
  type: 'result' | 'error';
  seq?: number;
  status: LaneStatus;
  normalized_offset: number | null;
  left_lane: Array<[number, number]>;
  right_lane: Array<[number, number]>;
  lane_center_x: number | null;
  breach_active: boolean;
  breach_count: number;
  latency_ms: number;
  measured_fps: number;
  annotated_b64?: string | null;
  detail?: string;
}
