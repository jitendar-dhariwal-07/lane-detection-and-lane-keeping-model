import type { ModelInfoResponse } from '../api/types';

interface ModelInfoPanelProps {
  modelInfo: ModelInfoResponse | null;
  error: string | null;
}

export function ModelInfoPanel({ modelInfo, error }: ModelInfoPanelProps) {
  if (error) {
    return (
      <section className="panel">
        <div className="alert alert-error">{error}</div>
      </section>
    );
  }
  if (!modelInfo) {
    return (
      <section className="panel">
        <p className="muted">Loading model metadata from /api/model/info...</p>
      </section>
    );
  }

  return (
    <section className="panel" aria-label="Model Information and Limitations">
      <h2>Model Information &amp; Validation Context</h2>
      <div className="stats-grid-4">
        <div className="metric-card">
          <span className="metric-label">Architecture</span>
          <strong className="metric-value">{modelInfo.name}</strong>
        </div>
        <div className="metric-card">
          <span className="metric-label">Dataset</span>
          <strong className="metric-value">{modelInfo.dataset}</strong>
        </div>
        <div className="metric-card">
          <span className="metric-label">Input Resolution</span>
          <strong className="metric-value">
            {modelInfo.input_size[1]}×{modelInfo.input_size[0]}
          </strong>
        </div>
        <div className="metric-card">
          <span className="metric-label">Runtime</span>
          <strong className="metric-value">{modelInfo.runtime}</strong>
        </div>
      </div>

      <div className="stats-grid-4">
        <div className="metric-card">
          <span className="metric-label">Official TuSimple Accuracy (Val)</span>
          <strong className="metric-value">
            {modelInfo.metrics.tusimple_accuracy != null
              ? modelInfo.metrics.tusimple_accuracy.toFixed(4)
              : 'N/A'}
          </strong>
        </div>
        <div className="metric-card">
          <span className="metric-label">TuSimple FP (Val)</span>
          <strong className="metric-value">
            {modelInfo.metrics.tusimple_fp != null
              ? modelInfo.metrics.tusimple_fp.toFixed(4)
              : 'N/A'}
          </strong>
        </div>
        <div className="metric-card">
          <span className="metric-label">TuSimple FN (Val)</span>
          <strong className="metric-value">
            {modelInfo.metrics.tusimple_fn != null
              ? modelInfo.metrics.tusimple_fn.toFixed(4)
              : 'N/A'}
          </strong>
        </div>
        <div className="metric-card">
          <span className="metric-label">Supplementary Mask F1 (Val)</span>
          <strong className="metric-value">
            {modelInfo.metrics.mask_f1 != null
              ? modelInfo.metrics.mask_f1.toFixed(4)
              : 'N/A'}
          </strong>
        </div>
      </div>

      <div className="metric-card">
        <span className="metric-label">Documented Limitations</span>
        <ul className="limitations-list">
          {modelInfo.limitations.map((item, idx) => (
            <li key={idx}>{item}</li>
          ))}
        </ul>
      </div>
    </section>
  );
}
