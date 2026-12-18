import type {
  HealthResponse,
  ImageInferenceResponse,
  FrameAnalysis,
  ModelInfoResponse,
  SessionReportResponse,
  SessionStatusResponse,
  VideoAnalyzeResponse,
} from './types';

export const API_BASE_URL =
  import.meta.env.VITE_API_URL?.replace(/\/+$/, '') || 'http://localhost:8000';

export const WS_BASE_URL =
  import.meta.env.VITE_WS_URL?.replace(/\/+$/, '') || 'ws://localhost:8000';

export const DEFAULT_LIVE_FPS = Number(
  import.meta.env.VITE_DEFAULT_LIVE_FPS || '10',
);

export const ALLOWED_VIDEO_EXTENSIONS = ['.mp4', '.avi', '.mov', '.webm'] as const;
export const MAX_UPLOAD_MB = 200;

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === 'string') return data.detail;
  } catch {
    // ignore JSON parse failure
  }
  return `Request failed with status ${res.status}`;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/api/health`);
  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  return res.json();
}

export async function fetchModelInfo(): Promise<ModelInfoResponse> {
  const res = await fetch(`${API_BASE_URL}/api/model/info`);
  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  return res.json();
}

export async function analyzeImage(file: File): Promise<ImageInferenceResponse> {
  const body = new FormData();
  body.append('file', file);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/infer/image`, { method: 'POST', body });
  } catch (error) {
    if (error instanceof TypeError) throw new Error(`Could not reach the LaneGuard backend at ${API_BASE_URL}.`);
    throw error;
  }
  if (!response.ok) throw new ApiError(await parseErrorDetail(response), response.status);
  return response.json();
}

export function validateVideoFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  const hasValidExt = ALLOWED_VIDEO_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasValidExt) {
    return `Unsupported file format. Allowed formats: ${ALLOWED_VIDEO_EXTENSIONS.join(', ')}`;
  }
  const sizeMb = file.size / (1024 * 1024);
  if (sizeMb > MAX_UPLOAD_MB) {
    return `File size (${sizeMb.toFixed(1)} MB) exceeds the ${MAX_UPLOAD_MB} MB upload limit.`;
  }
  if (file.size === 0) {
    return 'Selected file is empty.';
  }
  return null;
}

export async function uploadVideoForAnalysis(
  file: File,
): Promise<VideoAnalyzeResponse> {
  const formData = new FormData();
  formData.append('file', file);
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/api/videos/analyze`, {
      method: 'POST',
      body: formData,
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Could not reach the LaneGuard backend at ${API_BASE_URL}. Check that FastAPI is still running and that VITE_API_URL points to it.`,
      );
    }
    throw error;
  }
  if (!res.ok) {
    const msg =
      res.status === 429
        ? 'Another video analysis job is currently running. Please wait until it completes.'
        : await parseErrorDetail(res);
    throw new ApiError(msg, res.status);
  }
  return res.json();
}

export async function fetchSessionStatus(
  sessionId: string,
): Promise<SessionStatusResponse> {
  const res = await fetch(`${API_BASE_URL}/api/sessions/${sessionId}`);
  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  return res.json();
}

export async function fetchSessionReport(
  sessionId: string,
): Promise<SessionReportResponse> {
  const res = await fetch(`${API_BASE_URL}/api/sessions/${sessionId}/report`);
  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  return res.json();
}

export async function fetchSessionFrames(
  sessionId: string,
  startFrame: number,
  limit = 300,
): Promise<{ session_id: string; start_frame: number; total_frames: number; frames: FrameAnalysis[] }> {
  const query = new URLSearchParams({ start_frame: String(startFrame), limit: String(limit) });
  const res = await fetch(`${API_BASE_URL}/api/sessions/${sessionId}/frames?${query}`);
  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  return res.json();
}

export function getSessionVideoUrl(relativeOrAbsoluteUrl: string): string {
  if (relativeOrAbsoluteUrl.startsWith('http')) return relativeOrAbsoluteUrl;
  return `${API_BASE_URL}${relativeOrAbsoluteUrl}`;
}

export function getSessionCsvUrl(sessionId: string): string {
  return `${API_BASE_URL}/api/sessions/${sessionId}/report.csv`;
}

export function getLiveWsUrl(): string {
  return `${WS_BASE_URL}/ws/live`;
}
