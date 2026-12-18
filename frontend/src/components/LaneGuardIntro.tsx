import { type CSSProperties, useEffect, useRef } from 'react';

interface LaneGuardIntroProps {
  onSkip: () => void;
}

const WORD = 'LANEGUARD';

export function LaneGuardIntro({ onSkip }: LaneGuardIntroProps) {
  const skipRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    skipRef.current?.focus();
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    const timer = window.setTimeout(onSkip, reduced ? 80 : 4900);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onSkip();
    };
    window.addEventListener('keydown', onKeyDown);
    const motion = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const onMotionChange = (event: MediaQueryListEvent) => {
      if (event.matches) onSkip();
    };
    motion?.addEventListener?.('change', onMotionChange);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('keydown', onKeyDown);
      motion?.removeEventListener?.('change', onMotionChange);
    };
  }, [onSkip]);

  return (
    <div className="intro-overlay" role="dialog" aria-modal="true" aria-label="LaneGuard introduction">
      <div className="intro-shutter intro-shutter--top" aria-hidden="true" />
      <div className="intro-shutter intro-shutter--bottom" aria-hidden="true" />
      <div className="intro-zipper" aria-hidden="true" />

      <div className="intro-brand" aria-label="LANEGUARD">
        <span className="intro-kicker">DRIVER ASSISTANCE SYSTEMS</span>
        <div className="intro-word" aria-hidden="true">
          {Array.from(WORD).map((letter, index) => (
            <span className="intro-letter" style={{ '--letter-index': index } as CSSProperties} key={`${letter}-${index}`}>
              {letter}
            </span>
          ))}
        </div>
        <span className="intro-caption">LANE MONITORING · ACTIVE</span>
      </div>

      <div className="intro-magnifier" aria-hidden="true">
        <span className="magnifier-lens"><span className="magnifier-crosshair" /></span>
        <span className="magnifier-handle" />
      </div>

      <div className="intro-car" aria-hidden="true">
        <svg viewBox="0 0 176 82" role="presentation">
          <path d="M27 48 38 24c3-7 9-11 17-11h59c8 0 14 4 18 11l12 24 10 5v17H20V53z" fill="#101c28" stroke="#43BCCD" strokeWidth="3" />
          <path d="m46 27 8-9h59l10 18H39z" fill="#223249" stroke="#F1F5F9" strokeWidth="2" />
          <path d="M84 19v18M31 47h112M20 59h-8m152 0h-8" fill="none" stroke="#43BCCD" strokeWidth="3" strokeLinecap="round" />
          <circle className="intro-wheel" cx="48" cy="68" r="11" fill="#101c28" stroke="#9aabb8" strokeWidth="4" />
          <circle className="intro-wheel" cx="132" cy="68" r="11" fill="#101c28" stroke="#9aabb8" strokeWidth="4" />
          <circle cx="48" cy="68" r="3" fill="#F1F5F9" /><circle cx="132" cy="68" r="3" fill="#F1F5F9" />
          <path d="M147 45h12v7h-9z" fill="#FFC126" />
        </svg>
      </div>

      <div className="intro-bottomline" aria-hidden="true">
        <span>ROAD INSPECTION</span><span>01 — 03</span><span>LANEGUARD / SYSTEMS</span>
      </div>
      <button ref={skipRef} className="intro-skip" type="button" onClick={onSkip}>
        Skip intro <span aria-hidden="true">↗</span>
      </button>
      <span className="sr-only" aria-live="polite">LaneGuard introduction. The dashboard is loading behind this animation.</span>
    </div>
  );
}
