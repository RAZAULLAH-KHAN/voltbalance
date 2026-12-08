import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { api, enc } from "../api/client";
import type { Batch } from "../api/types";
import { AblationBars } from "../charts";
import { ProgressPanel } from "../components/ProgressPanel";
import { ChartCard, DataTable, EmptyState, ErrorBox, Icon, Skeleton, StatusPill } from "../components/ui";
import { useMode } from "../hooks/useSystem";
import { ABL_LABEL } from "../theme/colors";
import { num, secs } from "../theme/format";
import { StartBatch } from "./Compare";

interface AblRow {
  condition: string; variant: string; label: string; co2_kg: number; d_co2_kg_pct: number; energy_kwh: number; d_energy_kwh_pct: number;
  energy_per_wu: number; jobs_on_time: number; urgent_service_pct: number; breach_slots: number; restarts: number; flexible_ontime_pct: number; runtime_s: number;
}

export default function Ablation() {
  const { batchId } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { reviewer } = useMode();
  const [running, setRunning] = useState<{ id: string; n: number } | null>(null);
  const batches = useQuery({ queryKey: ["batches", "ablation"], queryFn: () => api.get<Batch[]>("/batches?kind=ablation") });
  const id = batchId ?? batches.data?.find((b) => b.status === "done")?.id;
  const q = useQuery({ queryKey: ["ablation", id], enabled: !!id, queryFn: () => api.get<{ batch: Batch; rows: AblRow[] }>(`/ablation/${enc(id!)}`) });
  const rows = q.data?.rows ?? [];
  const bars = Object.keys(ABL_LABEL).filter((v) => v !== "full").map((v) => ({
    variant: v,
    normal: rows.find((r) => r.variant === v && r.condition === "normal")?.d_co2_kg_pct,
    reduced: rows.find((r) => r.variant === v && r.condition === "reduced")?.d_co2_kg_pct,
  }));
  return (
    <div>
      <div className="page-head">
        <div><h1>Ablation Study</h1><p>Turn off one VoltBalance feature at a time and measure the change vs the full scheduler.</p></div>
        <select value={id ?? ""} onChange={(e) => nav(`/ablation/${enc(e.target.value)}`)}>
          {(batches.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.id} · {b.status}</option>)}
        </select>
      </div>
      {!reviewer && !running && <div style={{ marginBottom: 16 }}><StartBatch kind="ablation" onStarted={(bid, n) => setRunning({ id: bid, n })} /></div>}
      {running && <div style={{ marginBottom: 16 }}><ProgressPanel jobId={running.id} total={running.n} title="Running the ablation batch" onDone={() => { qc.invalidateQueries(); const b = running.id; setRunning(null); nav(`/ablation/${enc(b)}`); }} /></div>}
      {!id ? <EmptyState icon="flask" text="No ablation results yet." /> : q.isLoading ? <Skeleton h={400} /> : q.error ? <ErrorBox error={q.error} /> : (
        <div className="stack">
          <div className="row"><span className="caption">Batch <span className="mono">{q.data!.batch.id}</span> · {q.data!.batch.workers} workers · wall time {secs(q.data!.batch.wall_time_s)}</span><StatusPill status={q.data!.batch.status} />
            <a className="btn small" href={`/api/export/${enc(id)}.csv?table=ablation`}><Icon name="download" size={13} /> CSV</a></div>
          <ChartCard title="ΔCO₂ vs full VoltBalance" caption="Bigger bar = that feature matters more (positive = more CO₂ without it). Mean over 5 seeds." csv={() => bars}>
            <AblationBars rows={bars} labels={ABL_LABEL} />
          </ChartCard>
          <div className="card">
            <h3>All metrics per variant</h3>
            <DataTable rows={rows} csvName="ablation" cols={[
              { key: "condition", label: "Condition" },
              { key: "label", label: "Variant" },
              { key: "co2_kg", label: "CO₂ (kg)", num: true, render: (r) => num(r.co2_kg, 2) },
              { key: "d_co2_kg_pct", label: "ΔCO₂", num: true, render: (r) => `${r.d_co2_kg_pct > 0 ? "+" : ""}${num(r.d_co2_kg_pct, 2)}%` },
              { key: "d_energy_kwh_pct", label: "ΔEnergy", num: true, render: (r) => `${r.d_energy_kwh_pct > 0 ? "+" : ""}${num(r.d_energy_kwh_pct, 2)}%` },
              { key: "jobs_on_time", label: "Jobs on time", num: true, render: (r) => num(r.jobs_on_time, 1) },
              { key: "urgent_service_pct", label: "Urgent %", num: true, render: (r) => num(r.urgent_service_pct, 2) },
              { key: "flexible_ontime_pct", label: "Flexible on-time %", num: true, render: (r) => num(r.flexible_ontime_pct, 1) },
              { key: "breach_slots", label: "Breaches", num: true, render: (r) => num(r.breach_slots, 1) },
              { key: "restarts", label: "Restarts", num: true, render: (r) => num(r.restarts, 1) },
              { key: "runtime_s", label: "Run time (s)", num: true, render: (r) => num(r.runtime_s, 1) },
            ]} />
          </div>
        </div>
      )}
    </div>
  );
}
