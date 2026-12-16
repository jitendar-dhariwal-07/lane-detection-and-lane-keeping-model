import type { LaneStatus } from '../api/types';

interface OffsetGaugeProps {
  normalizedOffset: number | null;
  status: LaneStatus;
}

export function OffsetGauge({ normalizedOffset, status }: OffsetGaugeProps) {
  const unavailable = status === 'UNAVAILABLE' || normalizedOffset === null;
  const clamped = unavailable
    ? 0
    : Math.max(-1.2, Math.min(1.2, normalizedOffset));
  const markerLeftPct = ((clamped + 1.2) / 2.4) * 100;

  return (
    <div className="offset-card" data-testid="offset-gauge">
      <div className="offset-header">
        <span className="metric-label">Normalized Lateral Offset</span>
        <span className="offset-value">
          {unavailable ? 'UNAVAILABLE' : normalizedOffset.toFixed(3)}
        </span>
      </div>
      <div className="offset-track" role="img" aria-label="Lateral offset gauge">
        <div className="offset-zone-safe" />
        <div className="offset-center-line" title="Estimated lane center (0.0)" />
        {!unavailable && (
          <div
            className="offset-marker"
            style={{ left: `${markerLeftPct}%` }}
            title={`Vehicle proxy offset: ${normalizedOffset.toFixed(3)}`}
          />
        )}
      </div>
      <div className="offset-scale">
        <span>Left Boundary (-1.0)</span>
        <span>Lane Center (0.0)</span>
        <span>Right Boundary (+1.0)</span>
      </div>
    </div>
  );
}
