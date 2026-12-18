import { useEffect, useRef } from 'react';

interface LaneGuardIntroProps {
  onSkip: () => void;
}

/** Lightweight, original CSS road sequence; no video, model asset, or runtime dependency. */
export function LaneGuardIntro({ onSkip }: LaneGuardIntroProps) {
  const skipRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    skipRef.current?.focus();
    const motion = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    if (motion?.matches) {
      onSkip();
      return;
    }
    const timer = window.setTimeout(onSkip, 6900);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onSkip();
    };
    const onMotionChange = (event: MediaQueryListEvent) => {
      if (event.matches) onSkip();
    };
    window.addEventListener('keydown', onKeyDown);
    motion?.addEventListener?.('change', onMotionChange);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('keydown', onKeyDown);
      motion?.removeEventListener?.('change', onMotionChange);
    };
  }, [onSkip]);

  return (
    <div className="intro-overlay" role="dialog" aria-modal="true" aria-label="LaneGuard introduction">
      <div className="intro-sky" aria-hidden="true" />
      <div className="intro-horizon" aria-hidden="true" />
      <div className="intro-road-scene" aria-hidden="true">
        <div className="intro-road-surface" />
        <div className="intro-road-edge intro-road-edge--left" />
        <div className="intro-road-edge intro-road-edge--right" />
        <div className="intro-lane-lines" />
        <div className="intro-road-glow" />
      </div>
      <div className="intro-car" aria-hidden="true">
        <svg viewBox="0 0 240 150" role="presentation">
          <path d="m49 93 12-45c3-11 12-18 25-20l26-5c9-2 18-2 27 0l25 5c12 2 21 9 25 20l12 45 11 13v23H38v-23z" fill="#38243F" stroke="#EACCE3" strokeWidth="4" />
          <path d="m74 53 10-20 29-5c8-1 17-1 25 0l29 5 10 20-14 17H87z" fill="#DCC9EA" stroke="#FFF1F7" strokeWidth="3" />
          <path d="M120 29v39M77 74h86" fill="none" stroke="#FFF1F7" strokeWidth="3" />
          <path d="m46 94 25 4m123-4-25 4" stroke="#FF984D" strokeWidth="7" strokeLinecap="round" />
          <path d="M38 107h29m106 0h29" stroke="#FFF1F7" strokeWidth="4" strokeLinecap="round" />
          <path d="M58 126h31m62 0h31" stroke="#DCC9EA" strokeWidth="5" />
          <path d="M48 107v20m144-20v20" stroke="#22192A" strokeWidth="13" />
          <path d="M64 137h112" stroke="#EACCE3" strokeWidth="3" />
        </svg>
      </div>
      <div className="intro-brand">
        <span className="intro-kicker">DRIVER ASSISTANCE SYSTEMS</span>
        <h1>LANE<span>GUARD</span></h1>
        <p>Intelligent Lane Analysis. Safer Driving.</p>
      </div>
      <div className="intro-readout" aria-hidden="true">
        <span>ROAD MONITORING</span><span className="intro-readout-line" /><span>LANEGUARD / SYSTEMS</span>
      </div>
      <button ref={skipRef} className="intro-skip" type="button" onClick={onSkip}>
        Skip intro <span aria-hidden="true">↗</span>
      </button>
      <span className="sr-only" aria-live="polite">LaneGuard introduction. The dashboard is ready behind this animation.</span>
    </div>
  );
}
