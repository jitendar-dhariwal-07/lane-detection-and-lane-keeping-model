export type LaneStatus =
  | 'MAINTAINING'
  | 'DRIFTING_LEFT'
  | 'DRIFTING_RIGHT'
  | 'BREACH_LEFT'
  | 'BREACH_RIGHT'
  | 'UNAVAILABLE';

export interface VehicleReference {
  drive_side: 'RHD' | 'LHD';
  reference_x_ratio: number;
  reference_y_ratio: number;
}

export type LaneVisibilityState =
  | 'LANES_VISIBLE'
  | 'PARTIAL_LANES'
  | 'ONE_LANE_VISIBLE'
  | 'LANE_MARKINGS_NOT_VISIBLE'
  | 'INFRASTRUCTURE_AMBIGUITY'
  | 'TEMPORARY_LANE_LAYOUT'
  | 'UNAVAILABLE';
export type LaneVisibility = LaneVisibilityState;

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
  original_video_url?: string | null;
  lane_visibility_counts?: Partial<Record<LaneVisibilityState, number>>;
  road_scene_analysis_available?: boolean;
  road_scene_unavailable_reason?: string | null;
  analysis_available?: boolean;
  environment_category?: string;
  infrastructure?: InfrastructureAnalysis;
  unavailability_reason_counts?: Record<string, number>;
  infrastructure_evaluation?: string;
  lane_keeping?: { percentage: number; available_frames: number; total_frames: number } | null;
  supplementary_mask_validation_by_condition?: Record<string, Record<string, number | null>>;
}

export interface LiveFrameRequest {
  drive_side?: VehicleReference['drive_side'];
  reference_x_ratio?: number;
  reference_y_ratio?: number;
  type: 'frame';
  seq: number;
  timestamp_ms: number;
  activity_timezone?: string;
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
  lane_visibility_state?: LaneVisibilityState;
  confident_lane_count?: number;
  lane_confidence_left?: number | null;
  lane_confidence_right?: number | null;
  uncertainty_reasons?: string[];
  road_environment_category?: string | null;
  infrastructure_detections?: unknown[] | null;
  road_scene_analysis_available?: boolean;
  road_scene_unavailable_reason?: string | null;
}

export interface LiveErrorMessage {
  type: 'error';
  seq?: number;
  error?: string;
  detail?: string;
}

export type LiveServerMessage = LiveResultMessage | LiveErrorMessage;

export interface WeeklyDay {
  date: string;
  day_number: number;
  completed: boolean;
  calendar_state: 'completed' | 'missed' | 'today' | 'upcoming' | 'incomplete' | 'insufficient_data';
  quality_status: 'qualifying' | 'no_data' | 'incomplete' | 'insufficient_data';
  analysed_seconds: number;
  drift_pct: number | null;
  sessions: number;
  status: 'completed' | 'missed' | 'pending';
  valid_seconds: number;
  valid_frames: number;
  seconds: { uncertain: number; safe: number; drift_left: number; drift_right: number; breach_left: number; breach_right: number };
  average_confidence: number | null;
  average_offset: number | null;
  lane_keeping_pct: number | null;
  breach_pct: number | null;
  events: { drift_left: number; drift_right: number; breach_left: number; breach_right: number };
}
export interface WeeklyArchiveEntry {
  report_id: string; start_date: string; end_date: string; generated_at: string;
}
export interface WeeklyReport {
  start_date: string; end_date: string; timezone: string; week_number: number; today: string;
  completion_pct: number; total_qualifying_days: number; analysed_seconds: number;
  quality_status: string; minimum_valid_fraction: number; display_name: string; valid_sessions: number;
  report_id: string; report_status: 'ready' | 'preliminary' | 'no_data'; report_generated_at: string | null;
  report_archive: WeeklyArchiveEntry[];
  session_history: Array<{ session_id: string; date: string; started_at: string; source: string;
    valid_seconds: number; lane_keeping_pct: number | null; breach_pct: number | null; quality_status: string }>;
  minimum_valid_seconds: number; active_days: number; missed_days: number; sessions: number;
  valid_seconds: number; valid_frames: number; frames: number;
  lane_keeping_pct: number | null; breach_pct: number | null; drift_pct: number | null;
  breach_left_pct: number | null; breach_right_pct: number | null;
  average_offset: number | null; max_abs_offset: number | null; average_confidence: number | null;
  seconds: { uncertain: number; safe: number; drift_left: number; drift_right: number; breach_left: number; breach_right: number };
  events: WeeklyDay['events']; daily: WeeklyDay[];
  streak: { current: number; longest: number; consecutive_weeks: number };
  weekend: { active_days: number; sessions: number; valid_seconds: number };
  available_weeks: string[]; previous_lane_keeping_pct: number | null; change_percentage_points: number | null;
  best_day: string | null; highest_breach_day: string | null; frequent_breach_direction: string | null;
  vehicle_profiles: VehicleReference[];
}
