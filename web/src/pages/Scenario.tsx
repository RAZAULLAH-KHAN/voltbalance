import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Scenario } from "../api/types";
import { DemandChart, LimitChart, ScenarioCarbon } from "../charts";
import { AssumptionNote, ChartCard, DataTable, ErrorBox, Seg, Skeleton } from "../components/ui";
import { GPU_COLOR } from "../theme/colors";
import { num, slotClock } from "../theme/format";

const ASSUMPTIONS: [string, string, string][] = [
  ["GPU power (TDP)", "H100 700 W, A100 400 W, L4 72 W", "NVIDIA datasheets (proposal ref. 6)"],
  ["Idle power", "H100 70 W, A100 50 W, L4 16 W", "~10–20 % of TDP; assumption"],
  ["Throughput (WU/slot at 100 %)", "H100 2.5, A100 1.0, L4 0.45 (inference only)", "1 WU = work of one A100 at 100 % in 30 min"],
  ["Power-level speed", "100 % → 1.00, 80 % → 0.90, 60 % → 0.75", "GPUs lose less speed than power when capped"],
  ["Power limit", "Normal 45 kW; reduced 30 kW 17:00–21:00", "45 kW = 82 % of the 54.9 kW full-power draw"],
  ["Carbon intensity", "24 hourly values 260–560 g/kWh, ±3 % noise", "Grid-shaped: dirty night, solar dip, evening peak"],
  ["Urgent demand", "22 WU base → 58 WU peak 18–21 h, ±8 % noise", "Diurnal chat traffic; served in the same slot"],
  ["Flexible demand", "18 WU/slot ±15 %, max delay 6 slots (3 h)", "Background batch inference"],
  ["Training jobs", "8 jobs, 150–500 WU, ±10 % work, ±1 slot release", "Total ≈ 2 500 WU, feasible with room for shifting"],
  ["Restart cost", "5 WU lost on each resume", "Checkpoint reload; the first start is free"],
  ["Forecast error", "carbon ±5 %, urgent ±10 %, flexible = mean", "Predict step only; actuals revealed in Measure"],
];

export default function ScenarioPage() {
  const [condition, setCondition] = useState<"normal" | "reduced">("reduced");
  const [seed, setSeed] = useState(1);
  const [compare, setCompare] = useState(true);
  const { data, isLoading, error } = useQuery({
    queryKey: ["scenario", condition, seed],
    queryFn: () => api.get<Scenario>(`/scenario?condition=${condition}&seed=${seed}`),
  });
  return (
    <div>
      <div className="page-head">
        <div><h1>Scenario</h1><p>The simulated day every scheduler faces. Same seed → same workload for all schedulers.</p></div>
        <div className="row">
          <Seg value={condition} onChange={setCondition} options={[{ v: "normal", label: "Normal" }, { v: "reduced", label: "Reduced" }]} />
          <label className="row" style={{ gap: 6 }}>Seed
            <select value={seed} onChange={(e) => setSeed(Number(e.target.value))}>{[1, 2, 3, 4, 5].map((s) => <option key={s}>{s}</option>)}</select>
          </label>
        </div>
      </div>
      <ErrorBox error={error} />
      {isLoading || !data ? <Skeleton h={400} /> : (
        <div className="stack">
          <div className="grid g2">
            <div className="card">
              <h3>GPU inventory <AssumptionNote text="Counts are fixed by the assignment; power and throughput values are assumptions." /></h3>
              <DataTable rows={data.gpus} csvName="gpu_inventory" cols={[
                { key: "type", label: "Type", render: (r) => <span className="sched"><span className="dot" style={{ background: GPU_COLOR[r.type] }} />{r.type}</span> },
                { key: "count", label: "Count", num: true },
                { key: "tdp_w", label: "TDP (W)", num: true },
                { key: "idle_w", label: "Idle (W)", num: true },
                { key: "thr_infer", label: "Inference WU/slot", num: true },
                { key: "thr_train", label: "Training WU/slot", num: true, render: (r) => (r.thr_train ? String(r.thr_train) : "— (not used)") },
                { key: "wu_per_kw", label: "WU/kW", num: true },
              ]} />
              <p className="caption" style={{ marginTop: 8 }}>Total: <b>{data.totals.gpus} GPUs</b> · all at 100 % = <b>{num(data.totals.max_kw, 1)} kW</b> · all idle = {num(data.totals.idle_kw, 2)} kW</p>
            </div>
            <div className="card">
              <h3>Power levels</h3>
              <DataTable rows={data.power_levels.map((p) => ({ ...p, power: `${Math.round(p.level * 100)} % of TDP` }))} cols={[
                { key: "level", label: "Level", render: (r) => `${Math.round(r.level * 100)} %` },
                { key: "power", label: "Power drawn" },
                { key: "speed", label: "Speed factor σ", num: true },
              ]} />
              <p className="caption" style={{ marginTop: 8 }}>Each GPU runs exactly one level per slot. Lower levels give more work per kWh but less work per slot.</p>
            </div>
          </div>
          <div className="grid g2">
            <ChartCard title="Power limit" caption="Announced in advance (forecast = actual). Shaded: reduced-limit window 17:00–21:00."
              csv={() => data.slots} actions={<label className="row caption" style={{ gap: 4 }}><input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} />compare</label>}>
              <LimitChart slots={data.slots} compare={compare} />
            </ChartCard>
            <ChartCard title="Carbon intensity" caption="Hourly grid pattern (synthetic). Dashed: the noisy forecast schedulers see." csv={() => data.slots}>
              <ScenarioCarbon slots={data.slots} />
            </ChartCard>
          </div>
          <ChartCard title="Inference demand" caption="Urgent (live chat, never paused) and flexible (may wait ≤ 3 h). Dashed = forecasts." csv={() => data.slots}>
            <DemandChart slots={data.slots} />
          </ChartCard>
          <div className="card">
            <h3>Training jobs (seed {seed})</h3>
            <div className="grid g2">
              <DataTable rows={data.jobs} csvName={`jobs_seed${seed}`} cols={[
                { key: "id", label: "Job" },
                { key: "release", label: "Release", render: (r) => `${slotClock(r.release)} (s${r.release})` },
                { key: "deadline", label: "Deadline", render: (r) => `${slotClock(r.deadline + 1)} (s${r.deadline})` },
                { key: "work_wu", label: "Work (WU)", num: true, render: (r) => num(r.work_wu, 1) },
                { key: "max_gpus", label: "Max GPUs", num: true },
                { key: "types", label: "Allowed", render: (r) => r.types.join(", ") },
              ]} />
              <svg viewBox="0 0 420 210" width="100%" role="img" aria-label="job windows">
                {[0, 12, 24, 36, 48].map((s) => (
                  <g key={s}><line x1={30 + s * 8} x2={30 + s * 8} y1={0} y2={190} stroke="var(--grid)" />
                    <text x={30 + s * 8} y={204} fontSize={10} textAnchor="middle" fill="var(--muted)">{slotClock(s)}</text></g>
                ))}
                {data.jobs.map((j, i) => (
                  <g key={j.id}>
                    <text x={2} y={i * 23 + 16} fontSize={11} fill="var(--ink)">{j.id}</text>
                    <rect x={30 + j.release * 8} y={i * 23 + 4} width={(j.deadline - j.release + 1) * 8} height={16} rx={4} fill="#009E73" opacity={0.75} />
                    <text x={34 + j.release * 8} y={i * 23 + 16} fontSize={10} fill="white">{Math.round(j.work_wu)} WU</text>
                  </g>
                ))}
              </svg>
            </div>
            <p className="caption">Restart cost: {data.restart_cost_wu} WU per resume · flexible max delay: {data.max_delay_slots} slots.</p>
          </div>
          <div className="card">
            <h3>Assumptions <AssumptionNote /></h3>
            <DataTable rows={ASSUMPTIONS.map(([a, b, c]) => ({ item: a, value: b, why: c }))} cols={[
              { key: "item", label: "Item" }, { key: "value", label: "Value" }, { key: "why", label: "Justification" }]} />
          </div>
        </div>
      )}
    </div>
  );
}
