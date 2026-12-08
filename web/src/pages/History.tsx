import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, enc } from "../api/client";
import type { Batch, Benchmark, Run } from "../api/types";
import { DataTable, ErrorBox, Icon, SchedulerBadge, Seg, Skeleton, StatusPill, VerifyBadge } from "../components/ui";
import { useMode } from "../hooks/useSystem";
import { dateTime, num, secs, shortId } from "../theme/format";

export default function History() {
  const [tab, setTab] = useState<"runs" | "batches" | "benchmarks">("batches");
  const [f, setF] = useState({ scheduler: "", condition: "", status: "", kind: "", q: "" });
  const { reviewer } = useMode();
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["history"], queryFn: () => api.get<{ batches: Batch[]; benchmarks: Benchmark[]; runs: Run[] }>("/history") });
  const del = async (path: string) => {
    if (!window.confirm("Delete permanently?")) return;
    await api.del(path);
    qc.invalidateQueries();
  };
  const runs = useMemo(() => (data?.runs ?? []).filter((r) => (!f.scheduler || r.scheduler === f.scheduler) && (!f.condition || r.power_condition === f.condition)
    && (!f.status || r.status === f.status) && (!f.kind || r.batch_kind === f.kind) && (!f.q || r.id.includes(f.q))), [data, f]);
  const batches = useMemo(() => (data?.batches ?? []).filter((b) => (!f.status || b.status === f.status) && (!f.kind || b.kind === f.kind) && (!f.q || b.id.includes(f.q))), [data, f]);
  const benchmarks = useMemo(() => (data?.benchmarks ?? []).filter((b) => (!f.status || b.status === f.status) && (!f.q || b.id.includes(f.q))), [data, f]);
  const open = (b: Batch) => (b.kind === "grid" ? `/compare/${enc(b.id)}` : b.kind === "ablation" ? `/ablation/${enc(b.id)}` : b.kind === "single" ? null : null);
  return (
    <div>
      <div className="page-head"><div><h1>Experiment History</h1><p>Every run, batch and benchmark stored in SQLite.</p></div>
        <Seg value={tab} onChange={setTab} options={[{ v: "runs", label: `Runs (${data?.runs.length ?? 0})` }, { v: "batches", label: `Batches (${data?.batches.length ?? 0})` }, { v: "benchmarks", label: `Benchmarks (${data?.benchmarks.length ?? 0})` }]} />
      </div>
      <div className="card" style={{ marginBottom: 12 }}>
        <div className="row">
          {tab === "runs" && <>
            <select value={f.scheduler} onChange={(e) => setF({ ...f, scheduler: e.target.value })}><option value="">all schedulers</option>{["fifo", "reactive", "cadf", "voltbalance"].map((s) => <option key={s}>{s}</option>)}</select>
            <select value={f.condition} onChange={(e) => setF({ ...f, condition: e.target.value })}><option value="">all conditions</option><option>normal</option><option>reduced</option></select>
          </>}
          {tab !== "benchmarks" && <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}><option value="">all kinds</option>{["single", "grid", "ablation", "bench_ref", "bench_trial"].map((k) => <option key={k}>{k}</option>)}</select>}
          <select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="">any status</option>{["done", "running", "failed", "cancelled"].map((k) => <option key={k}>{k}</option>)}</select>
          <input placeholder="search id…" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
        </div>
      </div>
      <ErrorBox error={error} />
      {isLoading ? <Skeleton h={300} /> : (
        <div className="card">
          {tab === "runs" && <DataTable rows={runs} csvName="runs" maxHeight={620} rowKey={(r) => r.id} cols={[
            { key: "id", label: "Run", render: (r) => <Link to={`/runs/${enc(r.id)}`} className="mono">{r.run_key}</Link> },
            { key: "scheduler", label: "Scheduler", render: (r) => <SchedulerBadge name={r.scheduler} /> },
            { key: "batch_kind", label: "Kind" },
            { key: "co2_kg", label: "CO₂ (kg)", num: true, render: (r) => num(r.co2_kg, 1) },
            { key: "jobs_on_time", label: "On time", num: true },
            { key: "breach_slots", label: "Breaches", num: true },
            { key: "runtime_s", label: "Run time", num: true, render: (r) => secs(r.runtime_s) },
            { key: "status", label: "Status", render: (r) => <StatusPill status={r.status} /> },
            { key: "created_at", label: "Created", render: (r) => dateTime(r.created_at) },
            { key: "act", label: "", render: (r) => !reviewer && <button className="btn icon" title="Delete" onClick={() => del(`/runs/${enc(r.id)}`)}><Icon name="trash" size={14} /></button> },
          ]} />}
          {tab === "batches" && <DataTable rows={batches} csvName="batches" maxHeight={620} rowKey={(b) => b.id} cols={[
            { key: "id", label: "Batch", render: (b) => { const to = open(b); return to ? <Link className="mono" to={to}>{shortId(b.id)}</Link> : <span className="mono">{shortId(b.id)}</span>; } },
            { key: "kind", label: "Kind" },
            { key: "created_at", label: "Created", render: (b) => dateTime(b.created_at) },
            { key: "workers", label: "Workers", num: true },
            { key: "mode", label: "Mode" },
            { key: "n_tasks", label: "Runs", num: true },
            { key: "status", label: "Status", render: (b) => <StatusPill status={b.status} /> },
            { key: "wall_time_s", label: "Wall time", num: true, render: (b) => secs(b.wall_time_s) },
            { key: "verify_status", label: "Verify", render: (b) => <VerifyBadge status={b.verify_status} /> },
            { key: "act", label: "", render: (b) => <span className="row" style={{ gap: 4 }}>
              <a className="btn icon" title="Export CSV" href={`/api/export/${enc(b.id)}.csv?table=runs`}><Icon name="download" size={14} /></a>
              {!reviewer && <button className="btn icon" title="Delete" onClick={() => del(`/batches/${enc(b.id)}`)}><Icon name="trash" size={14} /></button>}</span> },
          ]} />}
          {tab === "benchmarks" && <DataTable rows={benchmarks} csvName="benchmarks" rowKey={(b) => b.id} cols={[
            { key: "id", label: "Benchmark", render: (b) => <Link className="mono" to={`/parallel/${enc(b.id)}`}>{shortId(b.id)}</Link> },
            { key: "created_at", label: "Created", render: (b) => dateTime(b.created_at) },
            { key: "workers_list", label: "Workers", render: (b) => String(b.workers_list) },
            { key: "reps", label: "Reps", num: true },
            { key: "mode", label: "Mode" },
            { key: "task_order", label: "Order" },
            { key: "serial_wall_s", label: "Serial", num: true, render: (b) => secs(b.serial_wall_s) },
            { key: "status", label: "Status", render: (b) => <StatusPill status={b.status} /> },
            { key: "verify_status", label: "Verify", render: (b) => <VerifyBadge status={b.verify_status} /> },
            { key: "note", label: "Note" },
            { key: "act", label: "", render: (b) => <a className="btn icon" title="Export CSV" href={`/api/export/${enc(b.id)}.csv?table=benchmark`}><Icon name="download" size={14} /></a> },
          ]} />}
        </div>
      )}
    </div>
  );
}
