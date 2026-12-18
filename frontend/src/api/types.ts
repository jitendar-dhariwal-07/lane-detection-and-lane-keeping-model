export type LaneStatus =
  | 'MAINTAINING'
  | 'DRIFTING_LEFT'
  | 'DRIFTING_RIGHT'
  | 'BREACH_LEFT'
  | 'BREACH_RIGHT'
  | 'UNAVAILABLE';

export type LaneVisibility = 'LANES_VISIBLE' | 'PARTIAL_LANES' | 'ONE_LANE_VISIBLE'
  | 'LANE_MARKINGS_NOT_VISIBLE' | 'INFRASTRUCTURE_AMBIGUITY'
  | 'TEMPORARY_LANE_LAYOUT' | 'UNAVAILABLE';

export interface InfrastructureAnalysis {
  classification: string;
  confidence: number | null;
  warnings: string[];
  reason?: string;
}

export interface HealthResponse {
  status: string;
  model_loaded: boolean;
  runtime: string;
  device: string;
}

export interface ModelInfoResponse {
  dataset: string;
  training_domains: string[];
  adaptation_status: string;
  evaluation_by_dataset?: Record<string, {
    status: string;
    protocol?: string;
    metrics: Record<string, number | null> | null;
  }>;
  evaluation_by_condition?: Record<string, Record<string, number | null>>;
}

export interface ImageInferenceResponse {
  lanes: unknown[];
  geometry: Record<string, unknown>;
  normalized_offset: number | null;
  confidence: number | null;
  lane_visibility: LaneVisibility;
  analysis_available: boolean;
  unavailability_reason: string | null;
  observation_scope: string;
  environment_category: string;
  infrastructure: InfrastructureAnalysis;
  lane_confidences: Record<string, number | null>;
  left_lane_confidence: number | null;
  right_lane_confidence: number | null;
  status: LaneStatus;
  breach_events: BreachEvent[];
  lane_keeping: { status: LaneStatus; normalized_offset: number | null } | null;
  latency_ms: number;
  annotated_b64: string | null;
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
  lane_keeping_pct: number | null;
  time_in_lane_sec: number | null;
  time_outside_lane_sec: number | null;
  breach_count: number;
  breach_events: BreachEvent[];
  annotated_video_url: string;
  original_video_url?: string;
  frame_analysis_url?: string;
  average_lane_offset?: number | null;
  average_left_lane_confidence?: number | null;
  average_right_lane_confidence?: number | null;
  timeline?: TimelineSegment[];
  analysis_available?: boolean;
  environment_category?: string;
  infrastructure?: InfrastructureAnalysis;
  lane_visibility_counts?: Record<string, number>;
  unavailability_reason_counts?: Record<string, number>;
  infrastructure_evaluation?: string;
  lane_keeping?: { percentage: number; available_frames: number; total_frames: number } | null;
  supplementary_mask_validation_by_condition?: Record<string, Record<string, number | null>>;
}

export interface TimelineSegment {
  type: 'SAFE' | 'DRIFTING' | 'BREACH' | 'UNCERTAIN' | string;
  status: LaneStatus;
  lane_visibility: LaneVisibility;
  start_frame: number;
  end_frame: number;
  start_sec: number;
  end_sec: number;
}

export interface FrameAnalysis {
  frame: number;
  timestamp_sec: number;
  status: LaneStatus;
  lane_visibility: LaneVisibility;
  analysis_available: boolean;
  unavailability_reason: string | null;
  normalized_offset: number | null;
  confidence: number | null;
  left_lane_confidence: number | null;
  right_lane_confidence: number | null;
  left_lane: Array<[number, number]> | null;
  right_lane: Array<[number, number]> | null;
  lane_center_x: number | null;
  reference_y: number | null;
  latency_ms: number;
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
  type: 'result';
  seq: number;
  status: LaneStatus;
  normalized_offset: number | null;
  left_lane: Array<[number, number]> | null;
  right_lane: Array<[number, number]> | null;
  lane_center_x: number | null;
  breach_active: boolean;
  breach_count: number;
  latency_ms: number;
  measured_fps: number;
  annotated_b64?: string | null;
  confidence?: number | null;
  lane_visibility?: LaneVisibility;
  analysis_available?: boolean;
  unavailability_reason?: string | null;
  observation_scope?: string;
  environment_category?: string;
  infrastructure?: InfrastructureAnalysis;
  left_lane_confidence?: number | null;
  right_lane_confidence?: number | null;
  lane_keeping?: { status: LaneStatus; normalized_offset: number | null } | null;
  events?: BreachEvent[];
}

export interface LiveErrorMessage {
  type: 'error';
  seq?: number;
  error?: string;
  detail?: string;
}

export type LiveServerMessage = LiveResultMessage | LiveErrorMessage;
