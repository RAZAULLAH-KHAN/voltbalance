import { useMemo } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { ProgressEvent } from "../api/types";
import { useJobEvents } from "../hooks/useJobEvents";
import { useMode } from "../hooks/useSystem";
import { SCHED_COLOR } from "../theme/colors";
import { secs } from "../theme/format";

/**
 * Live progress of a background batch/benchmark: overall bar, queue counters and one lane per worker
 * showing the experiment it is running now (from SSE task_started / task_done events).
 */
export function ProgressPanel({ jobId, total, onDone, title = "Running" }: {
  jobId: string;
  total?: number;
  onDone?: () => void;
  title?: string;
}) {
  const { events, finished, mode } = useJobEvents(jobId);
  const { reviewer } = useMode();
  const qc = useQueryClient();
  const state = useMemo(() => summarize(events), [events]);
  const tot = state.total || total || 0;
  if (finished && onDone) setTimeout(onDone, 0);
  const done = events.find((e) => e.type === "batch_done");
  return (
    <div className="card" style={{ borderColor: "var(--primary)" }}>
      <div className="card-head">
        <div>
          <h3>{done ? `Finished: ${done.status}` : title}</h3>
          <p className="caption">
            {state.trial ? `Trial ${state.trial}${state.nTrials ? `/${state.nTrials}` : ""} · workers = ${state.workers} · rep ${state.rep} · ` : ""}
            {state.phase ? `${state.phase} · ` : ""}
            {state.done}/{tot || "?"} runs · waiting {Math.max(0, (tot || 0) - state.done - state.running.length)} · running {state.running.length}
            {mode === "polling" && " · reconnecting… (polling)"}
          </p>
        </div>
        {!finished && !reviewer && (
          <button className="btn small danger" onClick={async () => {
            await api.post(`/batches/${encodeURIComponent(jobId)}/cancel`);
            qc.invalidateQueries();
          }}>Cancel</button>
        )}
      </div>
      <div className="progress"><div style={{ width: `${tot ? (100 * state.done) / tot : 0}%` }} /></div>
      {state.slot && !done && <p className="caption" style={{ marginTop: 6 }}>Slot {state.slot}/48</p>}
      {state.running.length > 0 && !done && (
        <div className="lanes">
          {state.running.map((r) => (
            <div className="lane" key={r.pid}>
              <span className="mono">worker {r.pid}</span>
              <span className="bar" style={{ borderLeft: `4px solid ${SCHED_COLOR[r.key.split("|")[0]] ?? "#999"}` }}>
                {r.key} · started at {secs(r.t)}
              </span>
            </div>
          ))}
        </div>
      )}
      {done && <p className="caption" style={{ marginTop: 6 }}>Wall time {secs(done.wall_time_s as number)} · verify {String(done.verify ?? "n/a")}</p>}
    </div>
  );
}

function summarize(events: ProgressEvent[]) {
  const running = new Map<number, { pid: number; key: string; t: number }>();
  let done = 0, total = 0, trial: number | string | undefined, nTrials: number | undefined, workers: number | undefined,
    rep: number | undefined, phase: string | undefined, slot: number | undefined;
  for (const e of events) {
    if (e.type === "task_started" && e.worker_pid !== undefined) running.set(e.worker_pid, { pid: e.worker_pid, key: e.run_key ?? "", t: e.t ?? 0 });
    if (e.type === "task_done") {
      if (e.worker_pid !== undefined) running.delete(e.worker_pid);
      done = e.done ?? done + 1;
      total = e.total ?? total;
    }
    if (e.type === "trial_started") {
      trial = e.trial; nTrials = e.n_trials; workers = e.workers; rep = e.rep; phase = undefined; running.clear(); done = 0;
    }
    if (e.type === "phase") { phase = e.phase; done = 0; }
    if (e.type === "slot") slot = e.slot;
  }
  return { running: [...running.values()], done, total, trial, nTrials, workers, rep, phase, slot };
}
