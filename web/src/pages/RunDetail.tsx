import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, enc } from "../api/client";
import type { Run, RunDetail as RD, SlotRecord } from "../api/types";
import { AllocationStack, CarbonChart, Co2PerSlotChart, PowerVsLimitChart, ServiceChart } from "../charts";
import { JobGantt } from "../components/Gantt";
import { ChartCard, DataTable, EmptyState, ErrorBox, Icon, MetricCard, SchedulerBadge, Seg, Skeleton, StatusPill } from "../components/ui";
import { SCHED_COLOR, SCHED_LABEL } from "../theme/colors";
import { download, num, secs, slotClock, toCSV } from "../theme/format";

export default function RunDetail() {
  const id = decodeURIComponent(useParams().id ?? "");
  const [by, setBy] = useState<"type" | "workload">("type");
  const [cmpId, setCmpId] = useState<string>("");
  const run = useQuery({ queryKey: ["run", id], queryFn: () => api.get<RD>(`/runs/${enc(id)}`) });
  const ts = useQuery({ queryKey: ["ts", id], queryFn: () => api.get<SlotRecord[]>(`/runs/${enc(id)}/timeseries`), retry: false });
  const r = run.data;
  const peers = useQuery({
    queryKey: ["peers", r?.power_condition, r?.seed],
    enabled: !!r,
    queryFn: () => api.get<Run[]>(`/runs?condition=${r!.power_condition}&seed=${r!.seed}&limit=200`),
  });
  const cmpTs = useQuery({ queryKey: ["ts", cmpId], enabled: !!cmpId, queryFn: () => api.get<SlotRecord[]>(`/runs/${enc(cmpId)}/timeseries`) });
  if (run.isLoading) return <Skeleton h={500} />;
  if (run.error || !r) return <ErrorBox error={run.error ?? new Error("Run not found")} />;
  const cmpRun = peers.data?.find((p) => p.id === cmpId);
  const peerOptions = (peers.data ?? []).filter((p) => p.id !== r.id && p.timeseries_path && p.ablation === "full")
    .filter((p, i, arr) => arr.findIndex((q) => q.scheduler === p.scheduler) === i);
  const solved = r.solver_log.filter((s) => s.status === "optimal").length;
  const timeLimited = r.solver_log.filter((s) => s.hit_time_limit).length;
  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="row" style={{ gap: 10 }}><SchedulerBadge name={r.scheduler} /> <span style={{ fontWeight: 400 }}>· {r.power_condition} · seed {r.seed}{r.ablation !== "full" ? ` · ${r.ablation}` : ""}</span></h1>
          <p className="row" style={{ gap: 8 }}><StatusPill status={r.status} /> run time {secs(r.runtime_s)} · batch <span className="mono">{r.batch_id}</span></p>
        </div>
        <div className="row">
          <select value={cmpId} onChange={(e) => setCmpId(e.target.value)} title="Overlay another scheduler's power line (same seed and condition)">
            <option value="">Compare with…</option>
            {peerOptions.map((p) => <option key={p.id} value={p.id}>{SCHED_LABEL[p.scheduler]} ({p.batch_id.slice(0, 12)})</option>)}
          </select>
          <button className="btn" disabled={!ts.data} onClick={() => download(`${r.run_key.replace(/\|/g, "_")}.csv`, toCSV(ts.data ?? []))}>
            <Icon name="download" size={15} /> Export CSV
          </button>
        </div>
      </div>
      {r.error && <div className="banner error"><pre style={{ margin: 0, whiteSpace: "pre-wrap" }}>{r.error}</pre></div>}
      <div className="cards">
        <MetricCard label="CO₂" value={num(r.co2_kg, 1)} unit="kg" formula="Σ P_t · 0.5 h · C_t / 1000" />
        <MetricCard label="Energy" value={num(r.energy_kwh, 1)} unit="kWh" formula="Σ P_t · 0.5 h" />
        <MetricCard label="Energy / useful work" value={num(r.energy_per_wu, 4)} unit="kWh/WU" formula="energy ÷ (urgent + flexible served + net training progress)" />
        <MetricCard label="Jobs on time" value={`${r.jobs_on_time} / 8`} formula={`total lateness ${r.total_lateness_slots} slots`} />
        <MetricCard label="Urgent served" value={num(r.urgent_service_pct, 2)} unit="%" />
        <MetricCard label="Breaches" value={r.breach_slots} unit={`slots · max ${num(r.breach_max_kw, 2)} kW`} formula={`breach energy ${num(r.breach_kwh, 2)} kWh`} />
        <MetricCard label="Restarts" value={r.restarts} formula="training resumes after a pause (5 WU each)" />
        <MetricCard label="Solver time" value={secs(r.solver_time_s)} formula={`${r.fallbacks} fallbacks, ${r.solver_timeouts} time-limit hits`} />
      </div>
      {ts.error ? <EmptyState text="No time series stored for this run (benchmark trials skip them to keep timing clean)." /> : !ts.data ? <Skeleton h={300} /> : (
        <div className="stack">
          <ChartCard title="Power vs limit" caption="Slots where power exceeds the limit are breaches (red). Grey band = reduced-limit window." csv={() => ts.data!}>
            <PowerVsLimitChart ts={ts.data} scheduler={r.scheduler} compare={cmpTs.data && cmpRun ? { ts: cmpTs.data, scheduler: cmpRun.scheduler } : undefined} />
          </ChartCard>
          <div className="grid g2">
            <ChartCard title="Carbon intensity and CO₂ per slot" caption="Two panels on one time axis: grid carbon (top) and CO₂ this schedule emitted (bottom).">
              <CarbonChart ts={ts.data} />
              <Co2PerSlotChart ts={ts.data} scheduler={r.scheduler} />
            </ChartCard>
            <ChartCard title="Chosen schedule" caption={by === "type" ? "Active GPUs by type (colour) and power level (opacity); grey = idle." : "Active GPUs by workload; grey = idle."}
              actions={<Seg value={by} onChange={setBy} options={[{ v: "type", label: "by type" }, { v: "workload", label: "by workload" }]} />}>
              <AllocationStack ts={ts.data} by={by} />
            </ChartCard>
          </div>
          <ChartCard title="Training jobs" caption="Filled = running, hatched = paused, ⟳ = restart (costs 5 WU), red bar = deadline.">
            <JobGantt jobs={r.jobs} ts={ts.data} color={SCHED_COLOR[r.scheduler]} />
          </ChartCard>
          <ChartCard title="Service" caption="Urgent demand vs served (should overlap: 100 %). Flexible backlog and work waiting longer than 3 h." csv={() => ts.data!}>
            <ServiceChart ts={ts.data} />
          </ChartCard>
          {r.scheduler === "voltbalance" && (
            <div className="card">
              <h3>Solver log (HiGHS)</h3>
              <p className="caption" style={{ marginBottom: 8 }}>{solved}/{r.solver_log.length} solves reached the gap (optimal); {timeLimited} hit the time limit; {r.fallbacks} fell back to CADF.</p>
              <DataTable rows={r.solver_log} csvName="solver_log" maxHeight={340} cols={[
                { key: "slot", label: "Slot", num: true, render: (s) => `${s.slot} (${slotClock(s.slot)})` },
                { key: "status", label: "Status", render: (s) => <span className={`pill ${s.status === "optimal" ? "done" : s.status === "fallback" || s.status === "highs_error" ? "failed" : "warn"}`}>{s.status}</span> },
                { key: "objective", label: "Objective", num: true, render: (s) => num(s.objective, 3) },
                { key: "mip_gap", label: "Gap", num: true, render: (s) => (s.mip_gap === null ? "—" : `${num(100 * s.mip_gap, 2)}%`) },
                { key: "solve_time_s", label: "Solve time (s)", num: true, render: (s) => num(s.solve_time_s, 3) },
                { key: "nodes", label: "B&B nodes", num: true },
                { key: "n_vars", label: "Vars", num: true },
                { key: "n_int_vars", label: "Int vars", num: true },
                { key: "n_constraints", label: "Rows", num: true },
              ]} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
