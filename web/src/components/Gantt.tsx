import { useState } from "react";
import type { GanttBar, JobRecord, SlotRecord } from "../api/types";
import { DANGER, SCHED_COLOR, SCHED_LABEL, SUCCESS } from "../theme/colors";
import { secs, slotClock } from "../theme/format";

/** Worker Gantt (FR-PAR-10): one row per worker, bars = experiments coloured by scheduler. */
export function WorkerGantt({ bars, wall }: { bars: GanttBar[]; wall: number }) {
  const [hover, setHover] = useState<GanttBar | null>(null);
  const pids = [...new Set(bars.map((b) => b.worker_pid))].sort(
    (a, b) => Math.min(...bars.filter((x) => x.worker_pid === a).map((x) => x.start)) - Math.min(...bars.filter((x) => x.worker_pid === b).map((x) => x.start)));
  const W = 900, rowH = 26, left = 56, top = 8;
  const H = top + pids.length * rowH + 30;
  const span = Math.max(wall, ...bars.map((b) => b.end)) * 1.04 || 1;
  const x = (t: number) => left + (t / span) * (W - left - 80);
  const ticks = Array.from({ length: 6 }, (_, i) => (span * i) / 5);
  const busy = pids.map((p) => bars.filter((b) => b.worker_pid === p).reduce((s, b) => s + b.end - b.start, 0));
  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Worker Gantt chart">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={top} y2={H - 24} stroke="var(--grid)" />
            <text x={x(t)} y={H - 8} textAnchor="middle" fontSize={11} fill="var(--muted)">{t.toFixed(0)} s</text>
          </g>
        ))}
        {pids.map((p, i) => (
          <g key={p}>
            <text x={4} y={top + i * rowH + 17} fontSize={11} fill="var(--muted)">W{i + 1}</text>
            <text x={W - 6} y={top + i * rowH + 17} fontSize={10} fill="var(--muted)" textAnchor="end">
              busy {busy[i].toFixed(0)}s
            </text>
          </g>
        ))}
        {bars.map((b) => {
          const i = pids.indexOf(b.worker_pid);
          return (
            <rect key={b.run_key} x={x(b.start)} y={top + i * rowH + 3} width={Math.max(1.5, x(b.end) - x(b.start) - 1.5)} height={rowH - 6}
              rx={3} fill={SCHED_COLOR[b.scheduler] ?? "#999"} stroke="var(--surface)" strokeWidth={1}
              opacity={hover && hover.run_key !== b.run_key ? 0.55 : 1}
              onMouseEnter={() => setHover(b)} onMouseLeave={() => setHover(null)} />
          );
        })}
        <line x1={x(wall)} x2={x(wall)} y1={top} y2={H - 24} stroke="var(--ink)" strokeDasharray="4 3" />
        <text x={x(wall) - 4} y={top + 10} fontSize={11} textAnchor="end" fill="var(--ink)">T(p) = {wall.toFixed(1)} s</text>
      </svg>
      <div className="row" style={{ fontSize: 12, marginTop: 4 }}>
        {Object.keys(SCHED_LABEL).map((s) => (
          <span key={s} className="sched" style={{ fontWeight: 500 }}><span className="dot" style={{ background: SCHED_COLOR[s], borderRadius: 2 }} />{SCHED_LABEL[s]}</span>
        ))}
        <span className="spacer" />
        {hover && <span className="mono">{hover.run_key} · {secs(hover.end - hover.start)} ({hover.start.toFixed(1)}–{hover.end.toFixed(1)} s)</span>}
      </div>
    </div>
  );
}

/** Training-job Gantt (FR-WEB-04 row 4): running, paused, restart ⟳, deadline |, finished ✓. */
export function JobGantt({ jobs, ts, color }: { jobs: JobRecord[]; ts: SlotRecord[]; color: string }) {
  const [hover, setHover] = useState<string | null>(null);
  const W = 900, left = 40, rowH = 24, top = 6;
  const H = top + jobs.length * rowH + 26;
  const x = (slot: number) => left + (slot / 48) * (W - left - 30);
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Training job Gantt chart">
        <defs>
          <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="6" stroke="var(--muted)" strokeWidth="1.2" opacity="0.5" />
          </pattern>
        </defs>
        {[0, 6, 12, 18, 24, 30, 36, 42, 48].map((s) => (
          <g key={s}>
            <line x1={x(s)} x2={x(s)} y1={top} y2={H - 20} stroke="var(--grid)" />
            <text x={x(s)} y={H - 6} fontSize={11} textAnchor="middle" fill="var(--muted)">{slotClock(s)}</text>
          </g>
        ))}
        <rect x={x(34)} y={top} width={x(42) - x(34)} height={H - 26 - top + 6} fill="var(--muted)" opacity={0.1} />
        {jobs.map((j, i) => {
          const y = top + i * rowH;
          const run = ts.map((r) => Number(r[`train_running_${j.job_id}`] ?? 0));
          const end = j.done_slot ?? 47;
          let prevRun = false, started = false;
          const cells = [];
          for (let s = j.release; s <= end; s++) {
            const on = run[s] === 1;
            const restart = on && !prevRun && started;
            if (on) started = true;
            cells.push(
              <g key={s}>
                <rect x={x(s)} y={y + 4} width={x(s + 1) - x(s) - 0.8} height={rowH - 8} rx={2}
                  fill={on ? color : started ? "url(#hatch)" : "var(--surface-2)"} />
                {restart && <text x={x(s) + 1} y={y + 2} fontSize={10} fill="var(--warning)">⟳</text>}
              </g>,
            );
            prevRun = on;
          }
          return (
            <g key={j.job_id} onMouseEnter={() => setHover(`${j.job_id}: release ${slotClock(j.release)}, deadline ${slotClock(j.deadline + 1)}, ` +
              `work ${j.work_wu.toFixed(0)} WU, ${j.done_slot !== null ? `done ${slotClock(j.done_slot + 1)}` : "not finished"}, restarts ${j.restarts}`)}
              onMouseLeave={() => setHover(null)}>
              <text x={4} y={y + 16} fontSize={11} fill="var(--ink)">{j.job_id}</text>
              {cells}
              <line x1={x(j.deadline + 1)} x2={x(j.deadline + 1)} y1={y + 1} y2={y + rowH - 1} stroke={DANGER} strokeWidth={2.5} />
              {j.done_slot !== null && (
                <text x={x(j.done_slot + 1) + 3} y={y + 16} fontSize={12} fill={j.on_time ? SUCCESS : DANGER}>{j.on_time ? "✓" : "late"}</text>
              )}
            </g>
          );
        })}
      </svg>
      <div className="row" style={{ fontSize: 12 }}>
        <span className="sched" style={{ fontWeight: 500 }}><span className="dot" style={{ background: color, borderRadius: 2 }} />running</span>
        <span className="sched" style={{ fontWeight: 500 }}><svg width="12" height="12"><rect width="12" height="12" fill="url(#hatch)" stroke="var(--border)" /></svg>paused</span>
        <span>⟳ restart</span><span style={{ color: DANGER }}>| deadline</span><span style={{ color: SUCCESS }}>✓ finished on time</span>
        <span className="spacer" />{hover && <span className="mono">{hover}</span>}
      </div>
    </div>
  );
}
