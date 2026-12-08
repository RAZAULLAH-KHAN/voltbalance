import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, enc } from "../api/client";
import type { Batch, CompareRow } from "../api/types";
import { CompareBars } from "../charts";
import { ProgressPanel } from "../components/ProgressPanel";
import { ChartCard, DataTable, EmptyState, ErrorBox, Icon, SchedulerBadge, Skeleton, StatusPill, VerifyBadge } from "../components/ui";
import { useMode } from "../hooks/useSystem";
import { num, pm, secs } from "../theme/format";

interface CompareData {
  batch: Batch;
  rows: CompareRow[];
  per_seed: Record<string, number | string>[];
  paired: { condition: string; seed: number; voltbalance_co2: number; best_baseline: string; best_baseline_co2: number; change_vs_best_pct: number; change_vs_fifo_pct: number }[];
  insights: string[];
}

export function StartBatch({ kind, onStarted }: { kind: "grid" | "ablation"; onStarted: (id: string, n: number) => void }) {
  const { busy, job } = useMode();
  const [workers, setWorkers] = useState(4);
  const [mode, setMode] = useState("dynamic");
  const [order, setOrder] = useState(kind === "ablation" ? "longest_first" : "given");
  const [err, setErr] = useState<unknown>(null);
  return (
    <div className="card">
      <h3>Start a new {kind === "grid" ? "40-run grid (4 schedulers × 2 conditions × 5 seeds)" : "ablation batch (5 variants × 2 conditions × 5 seeds = 50 runs)"}</h3>
      <div className="row">
        <label className="row" style={{ gap: 6 }}>Workers <select value={workers} onChange={(e) => setWorkers(Number(e.target.value))}>{[1, 2, 4, 6, 8].map((w) => <option key={w}>{w}</option>)}</select></label>
        <label className="row" style={{ gap: 6 }}>Mode <select value={mode} onChange={(e) => setMode(e.target.value)}><option value="dynamic">dynamic queue</option><option value="static">static blocks</option></select></label>
        <label className="row" style={{ gap: 6 }}>Order <select value={order} onChange={(e) => setOrder(e.target.value)}><option value="given">given</option><option value="longest_first">longest-first</option></select></label>
        <button className="btn primary" disabled={busy} title={busy ? `A batch is running (${job?.done}/${job?.total}).` : ""} onClick={async () => {
          setErr(null);
          try {
            const r = await api.post<{ batch_id: string; n_tasks: number }>("/batches", { kind, workers, mode, order });
            onStarted(r.batch_id, r.n_tasks);
          } catch (e) { setErr(e); }
        }}><Icon name="play" size={15} /> Start</button>
      </div>
      <ErrorBox error={err} />
    </div>
  );
}

export default function Compare() {
  const { batchId } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { reviewer } = useMode();
  const [running, setRunning] = useState<{ id: string; n: number } | null>(null);
  const [cond, setCond] = useState<"normal" | "reduced">("reduced");
  const [perSeed, setPerSeed] = useState(false);
  const batches = useQuery({ queryKey: ["batches", "grid"], queryFn: () => api.get<Batch[]>("/batches?kind=grid") });
  const id = batchId ?? batches.data?.find((b) => b.status === "done")?.id;
  const data = useQuery({ queryKey: ["compare", id], enabled: !!id, queryFn: () => api.get<CompareData>(`/compare/${enc(id!)}`) });
  const d = data.data;
  const rows = (d?.rows ?? []).filter((r) => r.power_condition === cond);
  const M = (k: string, nd = 2, best?: "min" | "max") => ({
    key: k, label: "", num: true, best, value: (r: CompareRow) => Number(r[`${k}_mean`]),
    render: (r: CompareRow) => pm(Number(r[`${k}_mean`]), Number(r[`${k}_std`]), nd),
  });
  const cols = [
    { key: "scheduler", label: "Scheduler", render: (r: CompareRow) => <SchedulerBadge name={String(r.scheduler)} /> },
    { ...M("co2_kg", 1, "min"), label: "CO₂ (kg)" },
    { ...M("energy_kwh", 1, "min"), label: "Energy (kWh)" },
    { ...M("energy_per_wu", 4, "min"), label: "kWh/WU" },
    { ...M("jobs_on_time", 1, "max"), label: "Jobs on time (/8)" },
    { ...M("urgent_service_pct", 2, "max"), label: "Urgent %" },
    { ...M("flexible_ontime_pct", 1, "max"), label: "Flexible on-time %" },
    { ...M("breach_slots", 1, "min"), label: "Breach slots" },
    { ...M("breach_max_kw", 2, "min"), label: "Max breach (kW)" },
    { ...M("restarts", 1, "min"), label: "Restarts" },
    { ...M("runtime_s", 2), label: "Run time (s)" },
  ];
  return (
    <div>
      <div className="page-head">
        <div><h1>Compare Schedulers</h1><p>Mean ± std over 5 seeds for 4 schedulers × 2 power conditions. Best value per column in bold.</p></div>
        <div className="row">
          <select value={id ?? ""} onChange={(e) => nav(`/compare/${enc(e.target.value)}`)}>
            {(batches.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.id} · p={b.workers} · {b.status}</option>)}
          </select>
          {id && <a className="btn" href={`/api/export/${enc(id)}.csv?table=compare`}><Icon name="download" size={15} /> CSV</a>}
        </div>
      </div>
      {!reviewer && !running && <div style={{ marginBottom: 16 }}><StartBatch kind="grid" onStarted={(bid, n) => setRunning({ id: bid, n })} /></div>}
      {running && <div style={{ marginBottom: 16 }}><ProgressPanel jobId={running.id} total={running.n} title="Running the 40-run grid" onDone={() => {
        qc.invalidateQueries(); const bid = running.id; setRunning(null); nav(`/compare/${enc(bid)}`);
      }} /></div>}
      {!id ? <EmptyState text="No grid results yet: run the 40-run grid." /> : data.isLoading ? <Skeleton h={400} /> : data.error ? <ErrorBox error={data.error} /> : d && (
        <div className="stack">
          <div className="row">
            <span className="caption">Batch <span className="mono">{d.batch.id}</span> · {d.batch.workers} workers · {d.batch.mode} · wall time {secs(d.batch.wall_time_s)}</span>
            <StatusPill status={d.batch.status} /><VerifyBadge status={d.batch.verify_status} />
          </div>
          {d.batch.verify_status === "fail" && <div className="banner error">Parallel results differ from the serial reference: see the History page for details.</div>}
          {d.insights.map((t) => <div key={t} className="banner info">{t}</div>)}
          <div className="card">
            <div className="row" style={{ marginBottom: 10 }}>
              <div className="seg">
                {(["normal", "reduced"] as const).map((c) => <button key={c} className={cond === c ? "on" : ""} onClick={() => setCond(c)}>{c === "normal" ? "Normal limit" : "Reduced limit"}</button>)}
              </div>
              <label className="row caption" style={{ gap: 4 }}><input type="checkbox" checked={perSeed} onChange={(e) => setPerSeed(e.target.checked)} /> show per-seed values</label>
            </div>
            {perSeed ? (
              <DataTable rows={d.per_seed.filter((r) => r.power_condition === cond)} csvName={`per_seed_${cond}`} cols={[
                { key: "scheduler", label: "Scheduler", render: (r) => <SchedulerBadge name={String(r.scheduler)} /> },
                { key: "seed", label: "Seed", num: true },
                { key: "co2_kg", label: "CO₂ (kg)", num: true, render: (r) => num(Number(r.co2_kg), 2) },
                { key: "energy_per_wu", label: "kWh/WU", num: true, render: (r) => num(Number(r.energy_per_wu), 4) },
                { key: "jobs_on_time", label: "On time", num: true },
                { key: "urgent_service_pct", label: "Urgent %", num: true, render: (r) => num(Number(r.urgent_service_pct), 2) },
                { key: "breach_slots", label: "Breaches", num: true },
                { key: "runtime_s", label: "Run time (s)", num: true, render: (r) => num(Number(r.runtime_s), 2) },
                { key: "id", label: "", render: (r) => <Link to={`/runs/${enc(String(r.id))}`}>open</Link> },
              ]} />
            ) : <DataTable rows={rows} cols={cols} csvName={`compare_${cond}`} />}
          </div>
          <div className="grid g2">
            <ChartCard title="CO₂ (kg / day)" caption="Lower is better. Error bars = std over seeds." csv={() => d.rows}><CompareBars rows={d.rows} metric="co2_kg" unit="kg" nd={1} /></ChartCard>
            <ChartCard title="Energy per useful work" caption="kWh per work unit actually served or trained. Lower is better." csv={() => d.rows}><CompareBars rows={d.rows} metric="energy_per_wu" unit="kWh/WU" nd={4} /></ChartCard>
            <ChartCard title="Training jobs on time" caption="Out of 8 jobs; target 8." csv={() => d.rows}><CompareBars rows={d.rows} metric="jobs_on_time" unit="jobs" domain={[0, 8]} /></ChartCard>
            <ChartCard title="Urgent service level" caption="% of urgent demand served in its slot; target 100 %." csv={() => d.rows}><CompareBars rows={d.rows} metric="urgent_service_pct" unit="%" nd={2} domain={[90, 100]} /></ChartCard>
            <ChartCard title="Power-limit breaches" caption="Slots where power exceeded the limit; target 0." csv={() => d.rows}><CompareBars rows={d.rows} metric="breach_slots" unit="slots" /></ChartCard>
            <ChartCard title="Run time per experiment" caption="Why VoltBalance tasks are long: one MILP solve per slot (this drives load imbalance)." csv={() => d.rows}><CompareBars rows={d.rows} metric="runtime_s" unit="s" nd={2} /></ChartCard>
          </div>
          {d.paired.length > 0 && (
            <div className="card">
              <h3>Per-seed paired CO₂ difference: VoltBalance vs best baseline</h3>
              <p className="caption" style={{ marginBottom: 8 }}>Shows whether the improvement is consistent seed by seed (negative = VoltBalance emitted less).</p>
              <DataTable rows={d.paired} csvName="paired_co2" cols={[
                { key: "condition", label: "Condition" }, { key: "seed", label: "Seed", num: true },
                { key: "voltbalance_co2", label: "VoltBalance CO₂", num: true, render: (r) => num(r.voltbalance_co2, 2) },
                { key: "best_baseline", label: "Best baseline", render: (r) => <SchedulerBadge name={r.best_baseline} /> },
                { key: "best_baseline_co2", label: "Its CO₂", num: true, render: (r) => num(r.best_baseline_co2, 2) },
                { key: "change_vs_best_pct", label: "Δ vs best", num: true, render: (r) => `${num(r.change_vs_best_pct, 2)}%` },
                { key: "change_vs_fifo_pct", label: "Δ vs FIFO", num: true, render: (r) => `${num(r.change_vs_fifo_pct, 2)}%` },
              ]} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
