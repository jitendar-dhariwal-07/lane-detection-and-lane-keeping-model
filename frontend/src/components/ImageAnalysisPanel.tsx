import { useEffect, useState } from 'react';
import { analyzeImage } from '../api/client';
import type { ImageInferenceResponse } from '../api/types';
import { LaneStatusBadge } from './LaneStatusBadge';

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

export function ImageAnalysisPanel() {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [result, setResult] = useState<ImageInferenceResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!file || typeof URL.createObjectURL !== 'function') { setPreview(null); return; }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const selectFile = (next: File | null) => {
    setFile(next);
    setResult(null);
    setError(next && next.size > MAX_IMAGE_BYTES ? 'Image exceeds the 5 MB backend upload limit.' : null);
  };

  const run = async () => {
    if (!file || error) return;
    setBusy(true);
    setError(null);
    try { setResult(await analyzeImage(file)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Image analysis failed.'); }
    finally { setBusy(false); }
  };

  return (
    <section className="image-analysis-page" aria-label="Image lane analysis">
      <header className="analysis-page-heading">
        <div><p className="eyebrow">STILL FRAME / MODEL REVIEW</p><h2>Image analysis</h2>
          <p className="muted">Inspect lane evidence in a single road image. Results come directly from the current LaneGuard model.</p></div>
      </header>
      <div className="image-upload-row">
        <label className="image-file-field"><span>Choose a road image</span>
          <input aria-label="Upload road image" type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" onChange={(event) => selectFile(event.target.files?.[0] ?? null)} />
        </label>
        <button type="button" className="btn btn-primary" disabled={!file || Boolean(error) || busy} onClick={() => void run()}>{busy ? 'Analyzing…' : 'Analyze image'}</button>
      </div>
      <p className="muted small">JPEG, PNG or WebP · up to 5 MB · single-frame geometry is an image-space estimate.</p>
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {(preview || result) && <div className={`image-review ${result ? 'image-review--complete' : ''}`}>
        {preview && <figure className="image-evidence"><figcaption>INPUT IMAGE</figcaption><img src={preview} alt="Selected road image" /></figure>}
        <figure className="image-evidence image-evidence--result"><figcaption>LANEGUARD DETECTION</figcaption>
          {result?.annotated_b64 ? <img src={`data:image/jpeg;base64,${result.annotated_b64}`} alt="LaneGuard lane detection overlay" /> : <div className="image-empty">{busy ? 'Processing frame…' : 'Detection output will appear here after analysis.'}</div>}
        </figure>
      </div>}
      {result && <section className="image-result" aria-label="Image analysis results">
        <div className="image-result-heading"><div><span className="metric-label">DETECTION STATUS</span><LaneStatusBadge status={result.status} /></div>
          {result.annotated_b64 && <a className="btn btn-secondary" href={`data:image/jpeg;base64,${result.annotated_b64}`} download={`${file?.name.replace(/\.[^.]+$/, '') ?? 'laneguard'}_lanes.jpg`}>Download annotated image</a>}
        </div>
        <div className="image-result-values"><div><span className="metric-label">Lane geometry</span><strong>{result.lane_visibility.replaceAll('_', ' ')}</strong></div>
          <div><span className="metric-label">Normalized offset</span><strong>{result.normalized_offset == null ? 'Unavailable' : result.normalized_offset.toFixed(3)}</strong></div>
          <div><span className="metric-label">Confidence</span><strong>{result.confidence == null ? 'Unavailable' : result.confidence.toFixed(2)}</strong></div>
          <div><span className="metric-label">Inference</span><strong>{result.latency_ms.toFixed(1)} ms</strong></div></div>
        {!result.analysis_available && <p className="muted small">Lane keeping unavailable: {(result.unavailability_reason ?? 'reliable lane geometry was not found').replaceAll('_', ' ')}.</p>}
        <p className="muted small">One image provides no temporal evidence. This result does not estimate lane departures over time or control the vehicle.</p>
      </section>}
    </section>
  );
}
