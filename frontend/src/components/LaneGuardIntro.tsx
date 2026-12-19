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
    const timer = window.setTimeout(onSkip, reduced ? 80 : 9600);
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
      <div className="intro-horizon-glow" aria-hidden="true" />
      <div className="intro-road-lines" aria-hidden="true"><i /><i /><i /></div>

      <div className="intro-brand" aria-label="LANEGUARD">
        <span className="intro-kicker">DRIVER ASSISTANCE / MONITOR</span>
        <div className="intro-word" aria-hidden="true">
          {Array.from(WORD).map((letter, index) => (
            <span className="intro-letter" style={{ '--letter-index': index } as CSSProperties} key={`${letter}-${index}`}>
              {letter}
            </span>
          ))}
        </div>
        <span className="intro-caption">LANE MONITORING · ROAD AWARENESS</span>
      </div>

      <div className="intro-magnifier" aria-hidden="true">
        <span className="magnifier-lens"><span className="magnifier-crosshair" /></span>
        <span className="magnifier-handle" />
      </div>

      <div className="intro-car" aria-hidden="true">
        <svg viewBox="0 0 260 210" role="presentation">
          <ellipse cx="130" cy="192" rx="111" ry="13" fill="#020811" opacity=".72" />
          <path d="m38 151 10-49c4-18 17-31 34-38l16-23c6-9 15-14 27-14h10c12 0 21 5 27 14l16 23c17 7 30 20 34 38l10 49-13 23H51z" fill="#102131" stroke="#63e7f2" strokeWidth="4" />
          <path d="m85 67 19-27c5-7 11-10 20-10h12c9 0 15 3 20 10l19 27-11 43H96z" fill="#263f51" stroke="#b8f5fa" strokeWidth="3" />
          <path d="M130 34v76M94 111h72" fill="none" stroke="#7796a6" strokeWidth="2" />
          <path d="m51 126 35-10h88l35 10-5 18-27 8H83l-27-8z" fill="#07111b" stroke="#557286" strokeWidth="3" />
          <path d="m48 119 37-8-8 16-31 8zM212 119l-37-8 8 16 31 8z" fill="#ffd04b" />
          <path d="M88 156h84l-12 21H100z" fill="#07111b" stroke="#43bccc" strokeWidth="3" />
          <path d="M55 94h-9m168 0h-9" stroke="#dcecf0" strokeWidth="5" strokeLinecap="round" />
        </svg>
      </div>

      <div className="intro-bottomline" aria-hidden="true">
        <span>ROAD INSPECTION</span><span>LANE AWARENESS SYSTEM</span><span>LANEGUARD</span>
      </div>
      <button ref={skipRef} className="intro-skip" type="button" onClick={onSkip}>
        Skip intro <span aria-hidden="true">↗</span>
      </button>
      <span className="sr-only" aria-live="polite">LaneGuard introduction. The dashboard is loading behind this animation.</span>
    </div>
  );
}
