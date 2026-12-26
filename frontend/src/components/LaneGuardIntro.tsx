import { type CSSProperties, useEffect, useRef } from 'react';
import { CityRoad, FrontCar } from './CityRoad';

export function LaneGuardIntro({ onSkip }: { onSkip: () => void }) {
  const skipRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    skipRef.current?.focus();
    const motion = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const timer = window.setTimeout(onSkip, motion?.matches ? 80 : 4900);
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') onSkip(); };
    const change = (e: MediaQueryListEvent) => { if (e.matches) onSkip(); };
    window.addEventListener('keydown', key);
    motion?.addEventListener?.('change', change);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('keydown', key);
      motion?.removeEventListener?.('change', change);
    };
  }, [onSkip]);
  return <div className="intro-overlay" role="dialog" aria-modal="true" aria-label="LaneGuard introduction">
    <div className="intro-city"><CityRoad /></div>
    <div className="intro-vehicle"><FrontCar /></div>
    <div className="intro-brand" aria-label="LANEGUARD">
      <span className="intro-kicker">DRIVER ASSISTANCE SYSTEMS</span>
      <div className="intro-word" aria-hidden="true">{Array.from('LANEGUARD').map((letter, i) =>
        <span className="intro-letter" style={{ '--letter-index': i } as CSSProperties} key={i}>{letter}</span>)}</div>
      <span className="intro-caption">LANE MONITORING</span>
    </div>
    <div className="intro-magnifier" aria-hidden="true"><span className="magnifier-lens"/><span className="magnifier-handle"/></div>
    <div className="intro-bottomline" aria-hidden="true">LANEGUARD / DRIVER CONSOLE</div>
    <button ref={skipRef} className="intro-skip" type="button" onClick={onSkip}>Skip intro</button>
  </div>;
}
