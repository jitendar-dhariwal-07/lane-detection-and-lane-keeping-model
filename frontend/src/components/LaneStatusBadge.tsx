import type { LaneStatus } from '../api/types';

interface LaneStatusBadgeProps {
  status: LaneStatus;
}

const STATUS_META: Record<
  LaneStatus,
  { label: string; tone: 'good' | 'warn' | 'danger' | 'muted' }
> = {
  MAINTAINING: { label: 'Maintaining Lane', tone: 'good' },
  DRIFTING_LEFT: { label: 'Drifting Left', tone: 'warn' },
  DRIFTING_RIGHT: { label: 'Drifting Right', tone: 'warn' },
  BREACH_LEFT: { label: 'Lane Breach (Left)', tone: 'danger' },
  BREACH_RIGHT: { label: 'Lane Breach (Right)', tone: 'danger' },
  UNAVAILABLE: { label: 'Lane Detection Unavailable', tone: 'muted' },
};

export function LaneStatusBadge({ status }: LaneStatusBadgeProps) {
  const meta = STATUS_META[status] ?? STATUS_META.UNAVAILABLE;
  return (
    <span
      className={`status-badge status-badge--${meta.tone}`}
      data-testid="lane-status-badge"
    >
      <span className="status-dot" aria-hidden="true" />
      {meta.label}
    </span>
  );
}
