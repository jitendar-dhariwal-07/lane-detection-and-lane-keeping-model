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
        <span className="magnifier-lens">
          <span className="magnifier-glass"><span className="magnifier-crosshair" /></span>
          <i className="magnifier-glint" />
        </span>
        <span className="magnifier-handle" />
      </div>

      <div className="intro-car" aria-hidden="true">
        <svg viewBox="0 0 260 210" role="presentation">
          <defs>
            <linearGradient id="car-body" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#496779"/><stop offset=".3" stopColor="#182f40"/><stop offset=".68" stopColor="#0b1a27"/><stop offset="1" stopColor="#314b59"/></linearGradient>
            <linearGradient id="car-glass" x1="0" x2=".8" y1="0" y2="1"><stop stopColor="#a5e6ed" stopOpacity=".78"/><stop offset=".22" stopColor="#36586c"/><stop offset=".72" stopColor="#152b3d"/><stop offset="1" stopColor="#07121c"/></linearGradient>
            <linearGradient id="car-light" x1="0" x2="1"><stop stopColor="#fff9d1"/><stop offset=".5" stopColor="#ffd34f"/><stop offset="1" stopColor="#f28d26"/></linearGradient>
            <linearGradient id="car-chrome" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#e4f5f7"/><stop offset=".45" stopColor="#557384"/><stop offset=".7" stopColor="#c1d6dc"/><stop offset="1" stopColor="#334c5d"/></linearGradient>
            <filter id="car-shadow" x="-.3" y="-.3" width="1.6" height="1.8"><feGaussianBlur stdDeviation="5"/></filter>
          </defs>
          <ellipse cx="130" cy="191" rx="103" ry="12" fill="#020811" opacity=".8" filter="url(#car-shadow)" />
          <g fill="#050a10" stroke="#738a96" strokeWidth="2">
            <path d="M34 135q-8 5-9 18l3 24q2 8 11 8h20q9 0 11-10l3-30z"/><path d="M226 135q8 5 9 18l-3 24q-2 8-11 8h-20q-9 0-11-10l-3-30z"/>
          </g>
          <path d="m39 150 8-48q4-23 24-36l18-11 13-25q5-10 17-13 11-3 22 0 12 3 17 13l13 25 18 11q20 13 24 36l8 48q1 11-6 19l-12 14q-7 7-19 7H76q-12 0-19-7l-12-14q-7-8-6-19z" fill="url(#car-body)" stroke="#c1d5db" strokeWidth="3" />
          <path d="M47 126q4-24 10-37 4-8 12-13l20-12m124 62q-4-24-10-37-4-8-12-13l-20-12" fill="none" stroke="#718c9a" strokeWidth="2" opacity=".8" />
          <path d="m82 68 18-28q5-8 14-10 16-4 32 0 9 2 14 10l18 28-9 40H91z" fill="url(#car-glass)" stroke="#d8eef0" strokeWidth="2.5" />
          <path d="m99 64 13-23q3-5 9-6l-8 67H94z" fill="#d9fbff" opacity=".13" />
          <path d="M130 36v70M90 109h80" fill="none" stroke="#91aeba" strokeWidth="2" opacity=".8" />
          <path d="m42 103-16-8q-5-2-8 2l-2 9q0 4 5 5l20 3zm176 0 16-8q5-2 8 2l2 9q0 4-5 5l-20 3z" fill="url(#car-body)" stroke="#aec4ca" strokeWidth="2" />
          <path d="m49 123 28-8 11 8-5 16-33 8-8-8zM211 123l-28-8-11 8 5 16 33 8 8-8z" fill="#b8d3dc" stroke="#e4f7f8" strokeWidth="2" />
          <path d="m52 126 20-6 7 4-4 9-24 7-4-4zM208 126l-20-6-7 4 4 9 24 7 4-4z" fill="url(#car-light)" />
          <path d="m83 143 11-5h72l11 5-6 17H89z" fill="#08131e" stroke="#6a8797" strokeWidth="2" />
          <path d="M99 146h62m-58 5h54m-49 5h44" stroke="url(#car-chrome)" strokeWidth="2" strokeLinecap="round" />
          <path d="M120 137h20l-3 5h-14z" fill="#63e7f2" stroke="#d7fbff" strokeWidth="1" />
          <path d="M75 166q55 12 110 0l-10 15H85z" fill="#101d27" stroke="#7993a0" strokeWidth="2" />
          <path d="M94 180h72" stroke="#43bccc" strokeWidth="2" opacity=".8" />
          <path d="M55 94q5-18 16-25m118 0q11 7 16 25" fill="none" stroke="#f0fbfc" strokeWidth="2" opacity=".5" />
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
