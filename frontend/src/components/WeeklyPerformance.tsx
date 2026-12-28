import { useCallback, useEffect, useState } from 'react';
import { fetchWeeklyReport, weeklyPdfUrl } from '../api/client';
import type { WeeklyDay, WeeklyReport } from '../api/types';

function localDate(d: Date) {
  return [d.getFullYear(), String(d.getMonth()+1).padStart(2,'0'), String(d.getDate()).padStart(2,'0')].join('-');
}
function shift(date: string, days: number) {
  const d = new Date(date + 'T12:00:00'); d.setDate(d.getDate()+days); return localDate(d);
}
function monday() {
  const d = new Date(); d.setDate(d.getDate() - (d.getDay()+6)%7); return localDate(d);
}
const percent = (n: number | null) => n == null ? 'Unavailable' : n.toFixed(1) + '%';
const duration = (n: number) => n >= 60 ? (n/60).toFixed(1) + ' min' : n.toFixed(1) + ' s';
const label = (s: string) => s.replaceAll('_', ' ');
const dateLabel = (s: string) => new Date(s + 'T12:00:00').toLocaleDateString(undefined, {month:'short', day:'numeric'});
const weekday = (s: string) => new Date(s + 'T12:00:00').toLocaleDateString(undefined, {weekday:'short'});
function CalendarDay({day, today, selected, select}: {day: WeeklyDay; today: string; selected: boolean; select: () => void}) {
  return <button type="button" className={'calendar-day state-' + day.calendar_state}
      aria-pressed={selected} onClick={select}>
    <span className="calendar-day-top"><strong>{weekday(day.date)}</strong><small>D{day.day_number}</small></span>
    <span className="calendar-date">{dateLabel(day.date)} {day.date === today && <small>Today</small>}</span>
    <span className="calendar-state">{label(day.calendar_state)}</span>
    <span>{duration(day.valid_seconds)} valid</span>
    <span className="calendar-meter" aria-label={"Lane keeping " + percent(day.lane_keeping_pct)}><i style={{width: (day.lane_keeping_pct ?? 0) + "%"}} /></span>
    <span>Keep {percent(day.lane_keeping_pct)}</span>
    <span>Breach {percent(day.breach_pct)}</span>
    <span>{day.sessions} sessions</span>
    <small>Quality · {label(day.quality_status)}</small>
  </button>;
}

export function WeeklyPerformance() {
  const [week, setWeek] = useState(monday);
  const [zone] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC');
  const [report, setReport] = useState<WeeklyReport | null>(null);
  const [weeks, setWeeks] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const [selectedDay, setSelectedDay] = useState('');
  const [downloading, setDownloading] = useState(false);
  const load = useCallback(() => fetchWeeklyReport(week, zone), [week, zone]);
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
  function navigate(next: string) { setSelectedDay(''); setWeek(next); }
  async function download(start: string, id?: string) {
    setDownloading(true); setError(null);
    try {
      const res = await fetch(weeklyPdfUrl(start, zone, id));
      if (!res.ok) throw new Error('Report could not be generated or retrieved.');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url; link.download = 'laneguard-' + start + '.pdf'; link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setRefresh(n => n+1);
    } catch (e) { setError(e instanceof Error ? e.message : 'Download failed.'); }
    finally { setDownloading(false); }
  }
  const day = report?.daily.find(d => d.date === selectedDay) ??
    report?.daily.find(d => d.date === report.today) ?? report?.daily[0];
  const history = report?.session_history.filter(s => s.date === day?.date) ?? [];
  return <section className="panel weekly-panel" aria-label="Mode C driver performance">
    <div className="panel-header">
      <div><p className="eyebrow">MODE C / PERFORMANCE</p><h2>Driver performance</h2>
        <p className="muted">Calendar, analysis and weekly reports from recorded sessions.</p></div>
      <button className="btn btn-secondary" onClick={() => setRefresh(n => n+1)}>Refresh</button>
    </div>
    <div className="weekly-controls">
      <button className="btn btn-secondary" onClick={() => navigate(shift(week,-7))}>Previous week</button>
      <label>Reporting week <select value={week} onChange={e => navigate(e.target.value)}>
        {[...new Set([monday(), week, ...weeks])].sort().reverse().map(w => <option key={w} value={w}>{w}</option>)}
      </select></label>
      <button className="btn btn-secondary" disabled={week >= monday()} onClick={() => navigate(shift(week,7))}>Next week</button>
    </div>
    {loading && <p role="status">Loading activity...</p>}
    {error && <p className="alert alert-error" role="alert">{error}</p>}
    {report && <>
      <section aria-label="Streak calendar">
        <div className="weekly-heading"><strong>Streak calendar · Week {report.week_number}</strong><span>{report.start_date} — {report.end_date}</span></div>
        <div className="stats-grid-4">
          <div className="metric-card"><span className="metric-label">Current day streak</span><strong className="metric-value">{report.streak.current} days</strong></div>
          <div className="metric-card"><span className="metric-label">Best day streak</span><strong className="metric-value">{report.streak.longest} days</strong></div>
          <div className="metric-card"><span className="metric-label">Weekly completion</span><strong className="metric-value">{report.active_days}/7 · {percent(report.completion_pct)}</strong></div>
          <div className="metric-card"><span className="metric-label">Total qualifying days</span><strong className="metric-value">{report.total_qualifying_days}</strong></div>
        </div>
        <div className="calendar-sheet">{report.daily.map(d => <CalendarDay key={d.date} day={d}
          today={report.today} selected={day?.date === d.date} select={() => setSelectedDay(d.date)} />)}</div>
        <p className="muted small">A qualifying day needs {duration(report.minimum_valid_seconds)} of valid analysis and at least {percent(report.minimum_valid_fraction*100)} evaluable time.</p>
      </section>
      <section aria-label="Performance analytics">
        <h3>Performance analytics</h3>
        <div className="stats-grid-4">
          <div className="metric-card"><span className="metric-label">Lane keeping</span><strong>{percent(report.lane_keeping_pct)}</strong></div>
          <div className="metric-card"><span className="metric-label">Breach</span><strong>{percent(report.breach_pct)}</strong></div>
          <div className="metric-card"><span className="metric-label">Drift</span><strong>{percent(report.drift_pct)}</strong></div>
          <div className="metric-card"><span className="metric-label">Data quality</span><strong>{label(report.quality_status)}</strong></div>
        </div>
        <p>Left breach {percent(report.breach_left_pct)} · Right breach {percent(report.breach_right_pct)} · Valid {duration(report.valid_seconds)} · Uncertain {duration(report.seconds.uncertain)}</p>
        {day && <div className="metric-card daily-detail" aria-label="Daily monitoring details">
          <h3>{weekday(day.date)}, {dateLabel(day.date)} · Daily performance</h3>
          <span>{day.sessions} sessions · {duration(day.analysed_seconds)} analysed · {duration(day.valid_seconds)} valid</span>
          <span>Keep {percent(day.lane_keeping_pct)} · Breach {percent(day.breach_pct)} · Drift {percent(day.drift_pct)}</span>
          <span>Breaches L {day.events.breach_left} / R {day.events.breach_right} · Quality {label(day.quality_status)}</span>
          {history.length ? <ul>{history.map(s => <li key={s.session_id}>{s.source} · {s.session_id} · {duration(s.valid_seconds)} valid · Keep {percent(s.lane_keeping_pct)} · Breach {percent(s.breach_pct)} · {label(s.quality_status)}</li>)}</ul> : <span>No sessions recorded for this day.</span>}
        </div>}
        <h3>Daily lane keeping trend</h3>
        <div className="weekly-chart" aria-label="Daily lane keeping percentage">{report.daily.map(d => <div className="chart-column" key={d.date}>
          <span>{d.lane_keeping_pct == null ? '—' : percent(d.lane_keeping_pct)}</span>
          <div className="chart-track"><i style={{height: (d.lane_keeping_pct ?? 0) + '%'}} /></div><small>{weekday(d.date)}</small>
        </div>)}</div>
      </section>
      <section aria-label="Weekly reports">
        <h3>Weekly reports</h3>
        <p>Week {report.week_number} · {report.report_status === 'ready' ? 'Ready to generate' : report.report_status === 'preliminary' ? 'Preliminary · insufficient qualifying days' : 'No recorded sessions'} · {report.report_generated_at ? 'Generated ' + new Date(report.report_generated_at).toLocaleDateString() : 'Not generated yet'}</p>
        <p className="muted small">Report ID · {report.report_id}</p>
        <button className="btn btn-primary" disabled={report.report_status === 'no_data' || downloading}
          onClick={() => void download(week)}>{downloading ? 'Preparing PDF...' : 'Download weekly PDF'}</button>
        <h4>Report archive</h4>
        {report.report_archive.length ? <ul>{report.report_archive.map(item => <li key={item.report_id}>
          {item.start_date} · {item.report_id} · {new Date(item.generated_at).toLocaleDateString()} {' '}
          <button className="btn btn-secondary" disabled={downloading} onClick={() => void download(item.start_date, item.report_id)}>Download PDF</button>
        </li>)}</ul> : <p className="muted">Generated reports will appear here.</p>}
      </section>
      <p className="muted small">Percentages exclude uncertain time. LaneGuard provides AI-based estimates and is not a certified safety assessment.</p>
    </>}
  </section>;
}
