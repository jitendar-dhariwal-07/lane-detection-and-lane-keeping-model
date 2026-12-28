import { useCallback, useEffect, useState } from 'react';
import { fetchWeeklyReport, weeklyPdfUrl } from '../api/client';
import type { WeeklyReport } from '../api/types';

function monday(d: Date) {
  const local = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  local.setDate(local.getDate() - (local.getDay() + 6) % 7);
  return [local.getFullYear(), String(local.getMonth() + 1).padStart(2, '0'), String(local.getDate()).padStart(2, '0')].join('-');
}
const percent = (n: number | null) => n == null ? '—' : n.toFixed(1) + '%';
const seconds = (n: number) => n >= 60 ? (n / 60).toFixed(1) + ' min' : n.toFixed(1) + ' s';

export function WeeklyPerformance() {
  const [week, setWeek] = useState(() => monday(new Date()));
  const [zone, setZone] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC');
  const [report, setReport] = useState<WeeklyReport | null>(null);
  const [weeks, setWeeks] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const [selectedDay, setSelectedDay] = useState('');
  const load = useCallback(async () => fetchWeeklyReport(week, zone), [week, zone]);
  useEffect(() => {
    let active = true;
    setLoading(true); setReport(null); setError(null);
    const update = async () => {
      try {
        const data = await load();
        if (active) { setReport(data); setWeeks(data.available_weeks); setError(null); }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : 'Weekly analytics unavailable.');
      } finally { if (active) setLoading(false); }
    };
    void update();
    const timer = window.setInterval(() => void update(), 15000);
    return () => { active = false; window.clearInterval(timer); };
  }, [load, refresh]);
  const day = report?.daily.find(d => d.date === selectedDay) ?? report?.daily.find(d => d.sessions > 0) ?? report?.daily[0];
  return <section className="panel weekly-panel" aria-label="Weekly driver performance">
    <div className="panel-header">
      <div><p className="eyebrow">MODE C / PERFORMANCE</p><h2>Weekly driver performance</h2>
        <p className="muted">Recorded lane analysis, grouped by local date.</p></div>
      <button className="btn btn-secondary" onClick={() => setRefresh(n => n + 1)}>Refresh</button>
    </div>
    <div className="weekly-controls">
      <label>Reporting week <select value={week} onChange={e => setWeek(e.target.value)}>
        {[...new Set([monday(new Date()), week, ...weeks])].sort().reverse().map(w => <option key={w} value={w}>{w}</option>)}
      </select></label>
      <label>Timezone <input type="text" value={zone} onChange={e => setZone(e.target.value)} onBlur={() => setRefresh(n => n + 1)} /></label>
      {report && report.active_days > 0
        ? <a className="btn btn-primary" href={weeklyPdfUrl(week, zone)} download="laneguard-weekly.pdf">Download PDF</a>
        : <button className="btn btn-primary" disabled>Download PDF</button>}
    </div>
    {loading && <p role="status">Loading weekly activity…</p>}
    {error && <p className="alert alert-error" role="alert">{error}</p>}
    {report && <>
      <div className="weekly-heading"><strong>Week {report.week_number}</strong><span>{report.start_date} — {report.end_date}</span></div>
      {report.sessions === 0 && <div className="weekly-empty">No recorded sessions this week. Run a live session or analyse a video to start tracking.</div>}
      <div className="stats-grid-4">
        <div className="metric-card"><span className="metric-label">Lane keeping</span><strong className="metric-value">{percent(report.lane_keeping_pct)}</strong></div>
        <div className="metric-card"><span className="metric-label">Breach</span><strong className="metric-value">{percent(report.breach_pct)}</strong></div>
        <div className="metric-card"><span className="metric-label">Valid duration</span><strong className="metric-value">{seconds(report.valid_seconds)}</strong></div>
        <div className="metric-card"><span className="metric-label">Active days</span><strong className="metric-value">{report.active_days} / 7</strong></div>
      </div>
      <div className="stats-grid-2">
        <div className="metric-card"><span className="metric-label">Weekly streak</span>
          <strong className="metric-value">{report.streak.consecutive_weeks} weeks</strong>
          <span>Daily streak · {report.streak.current} days · Best · {report.streak.longest} days</span></div>
        <div className="metric-card"><span className="metric-label">Weekend activity</span>
          <strong className="metric-value">{report.weekend.active_days} / 2 days</strong>
          <span>{report.weekend.sessions} session-days · {seconds(report.weekend.valid_seconds)} valid</span></div>
      </div>
      <h3>Seven-day activity</h3>
      <div className="week-days">{report.daily.map(d => <button type="button" className={'week-day ' + d.status} key={d.date}
        aria-pressed={day?.date === d.date} onClick={() => setSelectedDay(d.date)}>
        <strong>{new Date(d.date + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'short' })}</strong>
        <span>{d.status}</span><small>{seconds(d.valid_seconds)}</small>
      </button>)}</div>
      {day && <div className="metric-card daily-detail" aria-label="Daily monitoring details">
        <h3>{new Date(day.date + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })} · Daily monitoring</h3>
        <span>{day.sessions} sessions · {seconds(day.valid_seconds)} valid · {seconds(day.seconds.uncertain)} uncertain</span>
        <span>Lane keeping {percent(day.lane_keeping_pct)} · Breach {percent(day.breach_pct)} · {day.valid_frames} valid frames</span>
        <span>Breaches · Left {day.events.breach_left} / Right {day.events.breach_right} · Drifts · Left {day.events.drift_left} / Right {day.events.drift_right}</span>
      </div>}
      <h3>Daily lane keeping</h3>
      <div className="weekly-chart" aria-label="Daily lane keeping percentage">{report.daily.map(d => <div className="chart-column" key={d.date}>
        <span>{percent(d.lane_keeping_pct)}</span><div className="chart-track"><i style={{ height: (d.lane_keeping_pct ?? 0) + '%' }} /></div>
        <small>{d.date.slice(5)}</small>
      </div>)}</div>
      <div className="stats-grid-2">
        <div className="metric-card"><span className="metric-label">Boundary breaches</span><strong>Left {percent(report.breach_left_pct)} · Right {percent(report.breach_right_pct)}</strong>
          <span>Drift events · Left {report.events.drift_left} / Right {report.events.drift_right}</span></div>
        <div className="metric-card"><span className="metric-label">Weekly trend</span>
          <strong>{report.change_percentage_points == null ? 'Insufficient prior-week data' : (report.change_percentage_points > 0 ? '+' : '') + report.change_percentage_points.toFixed(1) + ' percentage points'}</strong>
          <span>Best day · {report.best_day || 'Unavailable'}</span></div>
      </div>
      <p className="muted small">{report.sessions} sessions · {report.valid_frames} valid frames · {seconds(report.seconds.uncertain)} uncertain · {report.missed_days} missed days. A daily streak counts consecutive completed days within the selected week. A weekly streak counts consecutive weeks with at least one completed day. A day requires {seconds(report.minimum_valid_seconds)} of valid analysis. Percentages exclude uncertain time. Model estimates are not certified safety assessments.</p>
    </>}
  </section>;
}
