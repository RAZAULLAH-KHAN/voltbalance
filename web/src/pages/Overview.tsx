import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { BenchSummaryRow, CompareRow, Machine } from "../api/types";
import { CompareBars, SpeedupChart } from "../charts";
import { ChartCard, EmptyState, MetricCard, Skeleton, VerifyBadge } from "../components/ui";
import { useMode } from "../hooks/useSystem";
import { num } from "../theme/format";

interface OverviewData {
  grid: { id: string; created_at: string; rows: CompareRow[]; insights: string[] } | null;
  benchmark: { id: string; summary: BenchSummaryRow[]; best: BenchSummaryRow; machine: Machine; verify: string } | null;
}

export function Cycle() {
  const steps = [
    ["1. Predict", "forecast the next 4 h of power limit, carbon and requests"],
    ["2. Plan", "the scheduler decides GPU type, power level, pause/delay"],
    ["3. Apply", "set GPU power levels, start/pause jobs, urgent top-up"],
    ["4. Measure", "actual power, CO₂, service and job progress → feedback"],
  ];
  return (
    <div className="cycle">
      {steps.map(([a, b]) => <div key={a}><b>{a}</b><span className="caption">{b}</span></div>)}
    </div>
  );
}

export default function Overview() {
  const { data, isLoading } = useQuery({ queryKey: ["overview"], queryFn: () => api.get<OverviewData>("/overview") });
  const { reviewer } = useMode();
  const row = (c: string, s: string) => data?.grid?.rows.find((r) => r.power_condition === c && r.scheduler === s);
  const vb = row("reduced", "voltbalance"), fifo = row("reduced", "fifo");
  const co2d = vb && fifo ? (100 * (Number(vb.co2_kg_mean) - Number(fifo.co2_kg_mean))) / Number(fifo.co2_kg_mean) : null;
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>VoltBalance</h1>
          <p>A Power- and Carbon-Aware Scheduler for Shared GPU Clusters · simulated 192-GPU cluster · 4 schedulers · parallel experiment runner</p>
        </div>
      </div>
      {isLoading ? <Skeleton h={110} /> : (
        <div className="cards">
          <MetricCard label="CO₂ vs FIFO (reduced)" value={co2d === null ? "—" : `${co2d > 0 ? "+" : ""}${num(co2d, 1)}%`}
            formula="(VoltBalance − FIFO) / FIFO, mean CO₂ over 5 seeds, reduced condition" />
          <MetricCard label="Breaches (VoltBalance, reduced)" value={vb ? num(Number(vb.breach_slots_mean), 1) : "—"} unit="slots"
            formula={fifo ? `FIFO: ${num(Number(fifo.breach_slots_mean), 1)} slots` : undefined} />
          <MetricCard label="Urgent served (VoltBalance)" value={vb ? num(Number(vb.urgent_service_pct_mean), 1) : "—"} unit="%" />
          <MetricCard label="Jobs on time (VoltBalance)" value={vb ? `${num(Number(vb.jobs_on_time_mean), 1)} / 8` : "—"} />
          <MetricCard label="Best measured speedup"
            value={data?.benchmark ? `${num(data.benchmark.best.speedup, 2)}×` : "—"}
            formula={data?.benchmark ? `at ${data.benchmark.best.workers} workers, E = ${num(100 * data.benchmark.best.efficiency, 0)}% (${data.benchmark.machine.cpu_model})` : undefined} />
        </div>
      )}
      {data?.grid?.insights?.map((t) => <div key={t} className="banner info">{t}</div>)}
      <div className="grid g2" style={{ marginBottom: 16 }}>
        <ChartCard title="CO₂ by scheduler" caption="Mean ± std over 5 seeds per condition. Simulated data." csv={() => data?.grid?.rows ?? []}>
          {data?.grid ? <CompareBars rows={data.grid.rows} metric="co2_kg" unit="kg" nd={0} /> :
            <EmptyState text="No results yet: run the 40-run grid." action={!reviewer && <Link className="btn primary" to="/compare">Run the grid</Link>} />}
        </ChartCard>
        <ChartCard title="Speedup vs workers" caption={data?.benchmark ? `Measured on ${data.benchmark.machine.cpu_model}; dashed = ideal S = p.` : "Run the speedup benchmark."}
          csv={() => (data?.benchmark?.summary ?? []) as unknown as Record<string, unknown>[]}>
          {data?.benchmark ? (
            <>
              <SpeedupChart summary={data.benchmark.summary} physical={data.benchmark.machine.physical_cores} />
              <VerifyBadge status={data.benchmark.verify} />
            </>
          ) : <EmptyState icon="cpu" text="No benchmark yet." action={!reviewer && <Link className="btn primary" to="/parallel">Open Parallel Lab</Link>} />}
        </ChartCard>
      </div>
      <div className="card" style={{ marginBottom: 16 }}>
        <h3>How it works: every 30 minutes</h3>
        <Cycle />
      </div>
      {!reviewer && (
        <div className="row">
          <Link className="btn primary" to="/run">Run a simulation</Link>
          <Link className="btn" to="/compare">Run 40-run grid</Link>
          <Link className="btn" to="/parallel">Run speedup benchmark</Link>
        </div>
      )}
    </div>
  );
}
