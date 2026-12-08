import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { api, enc } from "../api/client";
import type { Benchmark, GanttBar } from "../api/types";
import { EfficiencyChart, SpeedupChart } from "../charts";
import { WorkerGantt } from "../components/Gantt";
import { ProgressPanel } from "../components/ProgressPanel";
import { ChartCard, DataTable, EmptyState, ErrorBox, Icon, Skeleton, StatusPill, VerifyBadge } from "../components/ui";
import { useMode } from "../hooks/useSystem";
import { dateTime, num, secs } from "../theme/format";

function QueueDiagram() {
  const box = (x: number, y: number, w: number, h: number, title: string, sub: string, fill: string) => (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={8} fill={fill} stroke="var(--border)" />
      <text x={x + w / 2} y={y + h / 2 - 3} textAnchor="middle" fontSize={12} fontWeight={600} fill="var(--ink)">{title}</text>
      <text x={x + w / 2} y={y + h / 2 + 13} textAnchor="middle" fontSize={10} fill="var(--muted)">{sub}</text>
    </g>
  );
  return (
    <svg viewBox="0 0 720 200" width="100%" role="img" aria-label="Shared task queue design">
      <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" fill="var(--muted)" /></marker></defs>
      {box(10, 65, 140, 70, "Experiment list", "4 × 2 × 5 = 40 RunSpecs", "var(--surface-2)")}
      {box(190, 65, 130, 70, "Shared task queue", "one submit per run", "var(--warning-soft)")}
      {[0, 1, 2, 3].map((i) => box(370, 8 + i * 47, 120, 38, `Worker ${i + 1}`, "own process + memory", "var(--primary-soft)"))}
      {box(560, 65, 150, 70, "Combined results", "as_completed → sort → verify", "var(--surface-2)")}
      <line x1={150} y1={100} x2={188} y2={100} stroke="var(--muted)" markerEnd="url(#arr)" />
      {[0, 1, 2, 3].map((i) => (
        <g key={i}>
          <line x1={320} y1={100} x2={368} y2={27 + i * 47} stroke="var(--muted)" markerEnd="url(#arr)" />
          <line x1={490} y1={27 + i * 47} x2={558} y2={100} stroke="var(--muted)" markerEnd="url(#arr)" />
        </g>
      ))}
      <text x={344} y={196} textAnchor="middle" fontSize={10} fill="var(--muted)">RunSpec in (≈200 B) · RunSummary out (&lt; 1 KB) · no worker-to-worker messages</text>
    </svg>
  );
}

export default function ParallelLab() {
  const { benchmarkId } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { reviewer, busy, machine } = useMode();
  const [form, setForm] = useState({ workers: [1, 2, 4, 8], reps: 3, mode: "dynamic", order: "given" });
  const [running, setRunning] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [gp, setGp] = useState(4);
  const [grep, setGrep] = useState(1);
  const list = useQuery({ queryKey: ["benchmarks"], queryFn: () => api.get<Benchmark[]>("/benchmarks") });
  const done = (list.data ?? []).filter((b) => b.status === "done");
  const id = benchmarkId ?? (done.find((b) => b.mode === "dynamic" && b.task_order === "given") ?? done[0])?.id;
  const bm = useQuery({ queryKey: ["benchmark", id], enabled: !!id, queryFn: () => api.get<Benchmark>(`/benchmarks/${enc(id!)}`) });
  const gantt = useQuery({ queryKey: ["gantt", id, gp, grep], enabled: !!id && !!bm.data?.trials?.length,
    queryFn: () => api.get<{ bars: GanttBar[]; wall_time_s: number; imbalance_ratio: number; verify: string }>(`/benchmarks/${enc(id!)}/gantt?workers=${gp}&rep=${grep}`), retry: false });
  const b = bm.data;
  const phys = b?.machine?.physical_cores ?? machine?.physical_cores;
  const overs = form.workers.filter((w) => phys && w > phys);
  const toggleW = (w: number) => setForm((f) => ({ ...f, workers: f.workers.includes(w) ? f.workers.filter((x) => x !== w) : [...f.workers, w].sort((a, c) => a - c) }));
  const best = b?.summary?.reduce((a, r) => (r.speedup > a.speedup ? r : a), b.summary[0]);
  return (
    <div>
      <div className="page-head">
        <div><h1>Parallel Lab</h1><p>The PDC core: the same 40 independent experiments run with 1, 2, 4 and 8 worker processes.</p></div>
        <select value={id ?? ""} onChange={(e) => nav(`/parallel/${enc(e.target.value)}`)}>
          {(list.data ?? []).map((x) => <option key={x.id} value={x.id}>{x.id} · {x.mode}/{x.task_order} · {x.status}</option>)}
        </select>
      </div>
      <div className="grid g2" style={{ marginBottom: 16 }}>
        <div className="card">
          <h3>Machine</h3>
          {b?.machine || machine ? (() => { const m = (b?.machine ?? machine)!; return (
            <dl className="kv">
              <dt>CPU</dt><dd>{m.cpu_model}</dd>
              <dt>Cores</dt><dd>{m.physical_cores} physical / {m.logical_cores} logical</dd>
              <dt>RAM</dt><dd>{m.ram_gb} GB</dd>
              <dt>OS</dt><dd>{m.os}</dd>
              <dt>Versions</dt><dd>Python {m.python_version} · highspy {m.versions?.highspy} · numpy {m.versions?.numpy}</dd>
            </dl>); })() : <Skeleton h={100} />}
          {(b?.warnings ?? []).map((w) => <div key={w} className="banner warn" style={{ marginTop: 10, marginBottom: 0 }}>{w}</div>)}
        </div>
        <div className="card">
          <h3>Start benchmark</h3>
          {reviewer ? <p className="caption">Reviewer mode: read-only.</p> : (
            <>
              <div className="row" style={{ marginBottom: 10 }}>
                <span>Workers</span>
                {[1, 2, 4, 6, 8].map((w) => <label key={w} className="row" style={{ gap: 3 }}><input type="checkbox" checked={form.workers.includes(w)} onChange={() => toggleW(w)} />{w}</label>)}
                <label className="row" style={{ gap: 6 }}>Reps <input type="number" min={1} max={10} value={form.reps} onChange={(e) => setForm({ ...form, reps: Number(e.target.value) })} style={{ width: 64 }} /></label>
              </div>
              <div className="row" style={{ marginBottom: 10 }}>
                <label className="row" style={{ gap: 6 }}>Mode <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}><option value="dynamic">dynamic queue</option><option value="static">static blocks</option></select></label>
                <label className="row" style={{ gap: 6 }}>Order <select value={form.order} onChange={(e) => setForm({ ...form, order: e.target.value })}><option value="given">given</option><option value="longest_first">longest-first</option></select></label>
              </div>
              {overs.length > 0 && <div className="banner warn">{overs.join(", ")} workers on {phys} physical cores = oversubscription; efficiency will drop.</div>}
              <p className="caption">Task list: main 40-run grid (deterministic solver preset). For report numbers use the CLI: <code>vb benchmark --workers 1 2 4 8 --reps 3</code></p>
              <ErrorBox error={err} />
              <button className="btn primary" disabled={busy || !form.workers.length} onClick={async () => {
                setErr(null);
                try { const r = await api.post<{ benchmark_id: string }>("/benchmarks", form); setRunning(r.benchmark_id); } catch (e) { setErr(e); }
              }}><Icon name="play" size={15} /> Start benchmark</button>
            </>
          )}
        </div>
      </div>
      {running && (
        <div style={{ marginBottom: 16 }}>
          <div className="banner warn">Benchmark running: avoid using the computer for accurate timing.</div>
          <ProgressPanel jobId={running} total={40} title="Benchmark running" onDone={() => { qc.invalidateQueries(); const r = running; setRunning(null); nav(`/parallel/${enc(r)}`); }} />
        </div>
      )}
      {!id ? <EmptyState icon="cpu" text="No benchmark yet. Start one above (or run `vb benchmark` from the CLI)." /> : bm.isLoading ? <Skeleton h={400} /> : bm.error ? <ErrorBox error={bm.error} /> : b && (
        <div className="stack">
          <div className="row">
            <span className="caption">Benchmark <span className="mono">{b.id}</span> · {dateTime(b.created_at)} · mode {b.mode} · order {b.task_order} · {b.reps} reps · grid hash <span className="mono">{b.grid_hash}</span></span>
            <StatusPill status={b.status} />
          </div>
          {b.summary && b.summary.length > 0 ? (
            <>
              <div className="card">
                <div className="card-head"><h3>Results (Table 2)</h3><a className="btn small" href={`/api/export/${enc(b.id)}.csv?table=benchmark`}><Icon name="download" size={13} /> CSV</a></div>
                <DataTable rows={b.summary} cols={[
                  { key: "workers", label: "Workers p", num: true },
                  { key: "reps", label: "Clean reps", num: true, title: "Trials flagged as stalled (a run > 3× its serial time) are excluded from the statistics; raw mean in the tooltip",
                    render: (r) => <span title={r.mean_all_s ? `raw mean over all trials: ${num(r.mean_all_s, 2)} s` : ""}>{r.reps}/{r.n_trials ?? r.reps}</span> },
                  { key: "mean_s", label: "Mean T(p)", num: true, render: (r) => `${num(r.mean_s, 2)} s` },
                  { key: "std_s", label: "Std", num: true, render: (r) => `${num(r.std_s, 2)} s` },
                  { key: "speedup", label: "Speedup S(p)", num: true, render: (r) => `${num(r.speedup, 2)}×` },
                  { key: "efficiency", label: "Efficiency E(p)", num: true, render: (r) => `${num(100 * r.efficiency, 1)}%` },
                  { key: "karp_flatt", label: "Karp–Flatt e(p)", num: true, render: (r) => (r.karp_flatt === null ? "—" : num(r.karp_flatt, 3)) },
                  { key: "imbalance", label: "Imbalance", num: true, render: (r) => num(r.imbalance, 2) },
                  { key: "verify", label: "Verify", render: (r) => <VerifyBadge status={r.verify} /> },
                ]} />
                <p className="caption" style={{ marginTop: 8 }}>Serial loop (no pool): {secs(b.serial_wall_s)} · S(p) = T̄(1)/T̄(p), E(p) = S(p)/p, e(p) = (1/S − 1/p)/(1 − 1/p).
                  {best && ` Best: ${num(best.speedup, 2)}× at p = ${best.workers}.`}</p>
              </div>
              <div className="grid g2">
                <ChartCard title="Speedup vs workers" caption={`Measured on ${b.machine?.cpu_model}. Dashed = ideal S = p. Orange line = physical core count.`} csv={() => b.summary as unknown as Record<string, unknown>[]}>
                  <SpeedupChart summary={b.summary} physical={phys} />
                </ChartCard>
                <ChartCard title="Efficiency" caption="Light bar = more workers than physical cores (oversubscription)." csv={() => b.summary as unknown as Record<string, unknown>[]}>
                  <EfficiencyChart summary={b.summary} physical={phys} />
                </ChartCard>
              </div>
            </>
          ) : <EmptyState text="Benchmark has no completed trials yet." />}
          <ChartCard title="Worker Gantt" caption="Which worker ran which experiment and when. Long green bars = VoltBalance MILP runs; gaps at the end = tail imbalance."
            csv={() => (gantt.data?.bars ?? []) as unknown as Record<string, unknown>[]}
            actions={<>
              <select value={gp} onChange={(e) => setGp(Number(e.target.value))}>{(b.workers_list ?? []).map((w) => <option key={w} value={w}>p = {w}</option>)}</select>
              <select value={grep} onChange={(e) => setGrep(Number(e.target.value))}>{Array.from({ length: b.reps }, (_, i) => i + 1).map((r) => <option key={r} value={r}>rep {r}</option>)}</select>
            </>}>
            {gantt.data ? (
              <>
                <WorkerGantt bars={gantt.data.bars} wall={gantt.data.wall_time_s} />
                <p className="caption">Imbalance (max busy ÷ mean busy) = {num(gantt.data.imbalance_ratio, 2)} · verify <VerifyBadge status={gantt.data.verify} /></p>
              </>
            ) : <EmptyState text="No trial for this selection." />}
          </ChartCard>
          <div className="card">
            <h3>Correctness</h3>
            {b.verify_status === "pass" ? (
              <div className="banner ok"><Icon name="check" /> Every trial: 40/40 runs identical to the serial reference (metrics hash per run). Timing-sensitive runs: {b.reference?.timing_sensitive.length ?? 0}.</div>
            ) : b.verify_status === "fail" ? (
              <div className="banner error">Parallel results differ from the serial reference in at least one trial. See History → Batches for the mismatching runs.</div>
            ) : <p className="caption">Not verified yet.</p>}
          </div>
          <div className="card">
            <h3>How the shared queue works and why speedup is below ideal</h3>
            <QueueDiagram />
            <ul className="tight">
              <li><b>Dynamic queue:</b> each experiment is submitted separately; an idle worker takes the next waiting one (A2 Fig. 1). No worker-to-worker messages.</li>
              <li><b>Amdahl's law:</b> pool start-up (spawning Python processes, imports) and result aggregation are serial.</li>
              <li><b>Load imbalance:</b> 10 VoltBalance runs take ~25 s each while the other 30 take &lt; 0.1 s, so with many workers the batch ends with a tail.</li>
              <li><b>Overhead:</b> process creation and pickling of RunSpec/RunSummary (small by design).</li>
              <li><b>Oversubscription:</b> more workers than physical cores share execution units (hyper-threads), so efficiency drops.</li>
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
