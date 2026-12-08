import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api, enc } from "../api/client";
import type { Run } from "../api/types";
import { ProgressPanel } from "../components/ProgressPanel";
import { ErrorBox, Icon, SchedulerBadge, Seg, StatusPill } from "../components/ui";
import { useMode } from "../hooks/useSystem";
import { SCHED_COLOR, SCHED_LABEL, SCHEDULERS } from "../theme/colors";
import { dateTime, num } from "../theme/format";

export default function RunSimulator() {
  const { reviewer, busy, job } = useMode();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [form, setForm] = useState({ scheduler: "voltbalance", power_condition: "reduced", seed: 1, ablation: "full",
    highs_threads: 1, horizon_slots: 8, time_limit_s: 20, mip_rel_gap: 1 });
  const [active, setActive] = useState<{ job_id: string; run_id: string } | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const recent = useQuery({ queryKey: ["runs", "recent"], queryFn: () => api.get<Run[]>("/runs?limit=10&kind=single"), refetchInterval: 5000 });
  const set = (k: string, v: unknown) => setForm((f) => ({ ...f, [k]: v }));
  const invalid = form.seed < 1 || form.seed > 1000 || form.time_limit_s < 1 || form.time_limit_s > 120;
  const submit = async () => {
    setErr(null);
    try {
      const body = { ...form, mip_rel_gap: form.mip_rel_gap / 100,
        ...(form.scheduler !== "voltbalance" ? { ablation: "full", horizon_slots: null, time_limit_s: null, mip_rel_gap: null } : {}) };
      setActive(await api.post<{ job_id: string; run_id: string }>("/runs", body));
    } catch (e) { setErr(e); }
  };
  return (
    <div>
      <div className="page-head"><div><h1>Run Simulator</h1><p>Simulate one day (48 slots) for one scheduler, power condition and seed.</p></div></div>
      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.3fr) minmax(0, 1fr)" }}>
        <div className="card">
          <h3>New simulation</h3>
          {reviewer ? <p className="caption">Reviewer mode: starting runs is disabled.</p> : (
            <>
              <div className="field"><span>Scheduler</span>
                <Seg value={form.scheduler} onChange={(v) => set("scheduler", v)} options={SCHEDULERS.map((s) => ({ v: s, label: <><span className="dot" style={{ background: SCHED_COLOR[s] }} />{SCHED_LABEL[s]}</> }))} />
              </div>
              <div className="field"><span>Power condition</span>
                <Seg value={form.power_condition} onChange={(v) => set("power_condition", v)} options={[{ v: "normal", label: "Normal" }, { v: "reduced", label: "Reduced (17–21 h)" }]} />
              </div>
              <div className="field"><span>Seed (1–1000)</span>
                <input type="number" min={1} max={1000} value={form.seed} onChange={(e) => set("seed", Number(e.target.value))} />
              </div>
              <details open={form.scheduler === "voltbalance"}>
                <summary>Advanced (VoltBalance only)</summary>
                <div className="row" style={{ alignItems: "flex-start" }}>
                  <label className="field"><span>Horizon H (slots)</span><input type="number" min={1} max={16} value={form.horizon_slots} disabled={form.scheduler !== "voltbalance"} onChange={(e) => set("horizon_slots", Number(e.target.value))} /></label>
                  <label className="field"><span>Time limit (s)</span><input type="number" min={1} max={120} value={form.time_limit_s} disabled={form.scheduler !== "voltbalance"} onChange={(e) => set("time_limit_s", Number(e.target.value))} /></label>
                  <label className="field"><span>MIP gap (%)</span><input type="number" min={0.01} max={50} step={0.1} value={form.mip_rel_gap} disabled={form.scheduler !== "voltbalance"} onChange={(e) => set("mip_rel_gap", Number(e.target.value))} /></label>
                  <label className="field"><span>HiGHS threads</span><input type="number" min={1} max={16} value={form.highs_threads} disabled={form.scheduler !== "voltbalance"} onChange={(e) => set("highs_threads", Number(e.target.value))} /></label>
                  <label className="field"><span>Ablation</span>
                    <select value={form.ablation} disabled={form.scheduler !== "voltbalance"} onChange={(e) => set("ablation", e.target.value)}>
                      {["full", "no_power_levels", "no_carbon", "no_lookahead", "no_pausing"].map((a) => <option key={a}>{a}</option>)}
                    </select>
                  </label>
                </div>
              </details>
              {invalid && <div className="banner error">Seed must be 1–1000 and the time limit 1–120 s.</div>}
              <ErrorBox error={err} />
              <button className="btn primary" disabled={busy || invalid || !!(active && !reviewer && busy)} onClick={submit}
                title={busy ? `A batch is running (${job?.done}/${job?.total}). Wait or cancel.` : ""}>
                <Icon name="play" size={15} /> Run simulation
              </button>
              {busy && !active && <p className="caption" style={{ marginTop: 6 }}>Runner busy: {job?.kind} {job?.done}/{job?.total}. Wait or cancel it.</p>}
            </>
          )}
          {active && (
            <div style={{ marginTop: 14 }}>
              <ProgressPanel jobId={active.job_id} total={1} title="Simulating…" onDone={() => {
                qc.invalidateQueries({ queryKey: ["runs"] });
                nav(`/runs/${enc(active.run_id)}`);
              }} />
            </div>
          )}
        </div>
        <div className="card">
          <h3>Recent runs</h3>
          {(recent.data ?? []).length === 0 ? <p className="caption">No single runs yet.</p> : (
            <div className="stack" style={{ fontSize: 13 }}>
              {recent.data!.map((r) => (
                <div key={r.id} className="row" style={{ justifyContent: "space-between" }}>
                  <Link to={`/runs/${enc(r.id)}`}><SchedulerBadge name={r.scheduler} /> · {r.power_condition} · s{r.seed}{r.ablation !== "full" ? ` · ${r.ablation}` : ""}</Link>
                  <span className="row" style={{ gap: 6 }}><span className="mono">{num(r.co2_kg, 1)} kg</span><StatusPill status={r.status} /></span>
                  <span className="caption" style={{ width: "100%", marginTop: -8 }}>{dateTime(r.created_at)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
