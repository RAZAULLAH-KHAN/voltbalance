import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, ErrorBar, Legend, Line, LineChart, ReferenceArea,
  ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { BenchSummaryRow, CompareRow, SlotRecord } from "../api/types";
import { DANGER, GPU_COLOR, LEVEL_OPACITY, MUTED, SCHED_COLOR, SCHED_DASH, SCHED_LABEL, SCHEDULERS, WARNING } from "../theme/colors";
import { num, slotClock } from "../theme/format";

const TICKS = [0, 6, 12, 18, 24, 30, 36, 42, 48];

/** x-axis for 48-slot time series: 00:00 → 24:00, ticks every 3 h (slot shown in the tooltip). */
function timeAxis() {
  return <XAxis dataKey="slot" type="number" domain={[0, 48]} ticks={TICKS} tickFormatter={(s: number) => slotClock(s)} />;
}
function reducedWindow(show = true) {
  return show ? <ReferenceArea x1={34} x2={42} fill={MUTED} fillOpacity={0.12} ifOverflow="extendDomain"
    label={{ value: "reduced limit", position: "insideTop", fontSize: 10, fill: MUTED }} /> : null;
}
const tipLabel = (s: number) => `${slotClock(s)} (slot ${s})`;

/** Append a copy of the last row at slot 48 so step lines reach 24:00. */
export function withEnd<T extends { slot: number }>(rows: T[]): T[] {
  return rows.length ? [...rows, { ...rows[rows.length - 1], slot: 48 }] : rows;
}

/* ----------------------------------------------------------------- Run Detail */
export function PowerVsLimitChart({ ts, scheduler, compare }: { ts: SlotRecord[]; scheduler: string; compare?: { ts: SlotRecord[]; scheduler: string } }) {
  const data = withEnd(ts.map((r, i) => {
    const p = Number(r.power_kw), l = Number(r.limit_kw);
    return { slot: Number(r.slot), power: p, limit: l, base: Math.min(p, l), breach: Math.max(0, p - l),
      other: compare ? Number(compare.ts[i]?.power_kw) : undefined };
  }));
  return (
    <ResponsiveContainer width="100%" height={300}>
      <ComposedChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        {timeAxis()}
        <YAxis domain={[0, 60]} label={{ value: "kW", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={tipLabel} formatter={(v: number) => `${num(v, 2)} kW`} />
        <Legend />
        {reducedWindow()}
        <Area type="stepAfter" dataKey="base" stackId="p" name="Power (within limit)" stroke="none" fill={SCHED_COLOR[scheduler]} fillOpacity={0.35} isAnimationActive={false} />
        <Area type="stepAfter" dataKey="breach" stackId="p" name="Breach (over limit)" stroke="none" fill={DANGER} fillOpacity={0.55} isAnimationActive={false} />
        <Line type="stepAfter" dataKey="power" name={`${SCHED_LABEL[scheduler]} power`} stroke={SCHED_COLOR[scheduler]} strokeWidth={2} dot={false} isAnimationActive={false} />
        {compare && <Line type="stepAfter" dataKey="other" name={`${SCHED_LABEL[compare.scheduler]} power`} stroke={SCHED_COLOR[compare.scheduler]} strokeDasharray={SCHED_DASH[compare.scheduler] ?? "8 4"} strokeWidth={2} dot={false} isAnimationActive={false} />}
        <Line type="stepAfter" dataKey="limit" name="Power limit" stroke={DANGER} strokeDasharray="6 4" strokeWidth={2} dot={false} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function CarbonChart({ ts }: { ts: SlotRecord[] }) {
  const data = withEnd(ts.map((r) => ({ slot: Number(r.slot), actual: Number(r.carbon_actual), forecast: Number(r.carbon_forecast) })));
  return (
    <ResponsiveContainer width="100%" height={170}>
      <LineChart data={data} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        {timeAxis()}
        <YAxis domain={["auto", "auto"]} label={{ value: "gCO₂/kWh", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={tipLabel} formatter={(v: number) => `${num(v, 0)} g/kWh`} />
        <Legend />
        {reducedWindow()}
        <Line type="stepAfter" dataKey="actual" name="Actual" stroke="var(--ink)" strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line type="stepAfter" dataKey="forecast" name="Forecast" stroke={MUTED} strokeDasharray="5 4" strokeWidth={1.5} dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function Co2PerSlotChart({ ts, scheduler }: { ts: SlotRecord[]; scheduler: string }) {
  const data = ts.map((r) => ({ slot: Number(r.slot) + 0.5, co2: Number(r.co2_kg) }));
  return (
    <ResponsiveContainer width="100%" height={170}>
      <BarChart data={data} margin={{ top: 6, right: 12, left: 0, bottom: 0 }} barCategoryGap={1}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="slot" type="number" domain={[0, 48]} ticks={TICKS} tickFormatter={(s: number) => slotClock(s)} />
        <YAxis label={{ value: "kg CO₂", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={(s: number) => tipLabel(Math.floor(s))} formatter={(v: number) => `${num(v, 2)} kg`} />
        <Bar dataKey="co2" name="CO₂ per slot" fill={SCHED_COLOR[scheduler]} radius={[3, 3, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function AllocationStack({ ts, by }: { ts: SlotRecord[]; by: "type" | "workload" }) {
  const series: { key: string; label: string; color: string; opacity: number }[] = [];
  const keys = new Set<string>();
  ts.forEach((r) => Object.keys(r).forEach((k) => k.startsWith("gpus_") && !k.endsWith("_idle") && keys.add(k)));
  const data = withEnd(ts.map((r) => {
    const row: Record<string, number> & { slot: number } = { slot: Number(r.slot) };
    keys.forEach((k) => {
      const [, g, w, lv] = k.match(/^gpus_([^_]+)_(.+)_([\d.]+)$/) ?? [];
      const id = by === "type" ? `${g}@${lv}` : w.startsWith("train:") ? "training" : w;
      row[id] = (row[id] ?? 0) + Number(r[k] ?? 0);
    });
    row.idle = ["H100", "A100", "L4"].reduce((s, g) => s + Number(r[`gpus_${g}_idle`] ?? 0), 0);
    return row;
  }));
  if (by === "type") {
    for (const g of ["H100", "A100", "L4"]) for (const lv of ["1.0", "0.8", "0.6"])
      series.push({ key: `${g}@${lv}`, label: `${g} @ ${Math.round(Number(lv) * 100)}%`, color: GPU_COLOR[g], opacity: LEVEL_OPACITY[lv] });
  } else {
    series.push({ key: "urgent", label: "Urgent", color: "#1E3A8A", opacity: 1 },
      { key: "flexible", label: "Flexible", color: WARNING, opacity: 0.8 },
      { key: "training", label: "Training (all jobs)", color: "#009E73", opacity: 0.85 });
  }
  const present = series.filter((s) => data.some((d) => (d[s.key] ?? 0) > 0));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <ComposedChart data={data} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        {timeAxis()}
        <YAxis domain={[0, 192]} label={{ value: "GPUs", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={tipLabel} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        {reducedWindow()}
        {present.map((s) => (
          <Area key={s.key} type="stepAfter" dataKey={s.key} name={s.label} stackId="a" stroke="var(--surface)" strokeWidth={0.5}
            fill={s.color} fillOpacity={s.opacity} isAnimationActive={false} />
        ))}
        <Area type="stepAfter" dataKey="idle" name="Idle" stackId="a" stroke="none" fill={MUTED} fillOpacity={0.15} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function ServiceChart({ ts }: { ts: SlotRecord[] }) {
  const data = withEnd(ts.map((r) => ({ slot: Number(r.slot), demand: Number(r.urgent_demand_wu), served: Number(r.urgent_served_wu),
    backlog: Number(r.flex_backlog_wu), late: Number(r.flex_late_wu) })));
  return (
    <ResponsiveContainer width="100%" height={250}>
      <ComposedChart data={data} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        {timeAxis()}
        <YAxis label={{ value: "Work units", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={tipLabel} formatter={(v: number) => `${num(v, 1)} WU`} />
        <Legend />
        <Line type="stepAfter" dataKey="demand" name="Urgent demand" stroke="#1E3A8A" strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line type="stepAfter" dataKey="served" name="Urgent served" stroke="#009E73" strokeDasharray="5 3" strokeWidth={2} dot={false} isAnimationActive={false} />
        <Area type="stepAfter" dataKey="backlog" name="Flexible backlog" stroke={WARNING} fill={WARNING} fillOpacity={0.15} isAnimationActive={false} />
        <Area type="stepAfter" dataKey="late" name="Flexible late (> 3 h)" stroke={DANGER} fill={DANGER} fillOpacity={0.3} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

/* ----------------------------------------------------------------- Compare */
export function CompareBars({ rows, metric, unit, nd = 1, domain }: { rows: CompareRow[]; metric: string; unit: string; nd?: number; domain?: [number, number] }) {
  const data = ["normal", "reduced"].map((c) => {
    const o: Record<string, number | string | number[]> = { condition: c === "normal" ? "Normal limit" : "Reduced limit (17–21 h)" };
    rows.filter((r) => r.power_condition === c).forEach((r) => {
      o[String(r.scheduler)] = Number(r[`${metric}_mean`]);
      o[`${r.scheduler}_err`] = Number(r[`${metric}_std`]);
    });
    return o;
  });
  return (
    <ResponsiveContainer width="100%" height={230}>
      <BarChart data={data} margin={{ top: 14, right: 8, left: 0, bottom: 0 }} barGap={2}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="condition" />
        <YAxis domain={domain ?? [0, "auto"]} label={{ value: unit, angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip formatter={(v: number) => `${num(v, nd)} ${unit}`} />
        <Legend />
        {SCHEDULERS.map((s) => (
          <Bar key={s} dataKey={s} name={SCHED_LABEL[s]} fill={SCHED_COLOR[s]} radius={[4, 4, 0, 0]} isAnimationActive={false}>
            <ErrorBar dataKey={`${s}_err`} width={4} strokeWidth={1} stroke="var(--ink)" />
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ----------------------------------------------------------------- Parallel Lab */
export function SpeedupChart({ summary, physical }: { summary: BenchSummaryRow[]; physical?: number }) {
  const t1 = summary[0];
  const data = summary.map((r) => ({
    p: r.workers, speedup: r.speedup, ideal: r.workers,
    err: t1 ? r.speedup * Math.hypot(r.std_s / r.mean_s, t1.std_s / t1.mean_s) : 0,
  }));
  const maxP = Math.max(...summary.map((r) => r.workers), 1);
  return (
    <ResponsiveContainer width="100%" height={280}>
      <ComposedChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 14 }}>
        <CartesianGrid />
        <XAxis dataKey="p" type="number" domain={[1, maxP]} ticks={summary.map((r) => r.workers)} label={{ value: "Workers p", position: "insideBottom", offset: -6, fontSize: 11 }} />
        <YAxis domain={[0, maxP]} label={{ value: "Speedup S(p)", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip formatter={(v: number, n: string) => (n === "Ideal S = p" ? v : `${num(v, 2)}×`)} labelFormatter={(p) => `p = ${p}`} />
        <Legend verticalAlign="top" />
        {physical ? <ReferenceLine x={physical} stroke={WARNING} strokeDasharray="3 3" label={{ value: `${physical} physical cores`, fontSize: 10, fill: WARNING, position: "insideTopRight" }} /> : null}
        <Line dataKey="ideal" name="Ideal S = p" stroke={MUTED} strokeDasharray="6 4" dot={false} isAnimationActive={false} />
        <Line dataKey="speedup" name="Measured" stroke="#009E73" strokeWidth={2.5} dot={{ r: 5, fill: "#009E73" }} isAnimationActive={false}>
          <ErrorBar dataKey="err" width={5} stroke="var(--ink)" />
        </Line>
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function EfficiencyChart({ summary, physical }: { summary: BenchSummaryRow[]; physical?: number }) {
  const data = summary.map((r) => ({ p: `p = ${r.workers}`, workers: r.workers, eff: 100 * r.efficiency }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="p" />
        <YAxis domain={[0, 110]} label={{ value: "Efficiency E(p) %", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip formatter={(v: number) => `${num(v, 1)}%`} />
        <ReferenceLine y={100} stroke={MUTED} strokeDasharray="6 4" label={{ value: "ideal 100%", fontSize: 10, fill: MUTED, position: "insideTopLeft" }} />
        <Bar dataKey="eff" name="Efficiency" radius={[4, 4, 0, 0]} isAnimationActive={false} label={{ position: "top", fontSize: 11, formatter: (v: number) => `${v.toFixed(0)}%` }}>
          {data.map((d) => <Cell key={d.p} fill={physical && d.workers > physical ? "#7BC8A4" : "#009E73"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ----------------------------------------------------------------- Ablation */
export function AblationBars({ rows, labels }: { rows: { variant: string; normal?: number; reduced?: number }[]; labels: Record<string, string> }) {
  const data = rows.map((r) => ({ ...r, name: labels[r.variant] ?? r.variant }));
  return (
    <ResponsiveContainer width="100%" height={60 + rows.length * 56}>
      <BarChart data={data} layout="vertical" margin={{ top: 6, right: 30, left: 30, bottom: 6 }}>
        <CartesianGrid horizontal={false} />
        <XAxis type="number" label={{ value: "ΔCO₂ vs full VoltBalance (%)", position: "insideBottom", offset: -2, fontSize: 11 }} />
        <YAxis type="category" dataKey="name" width={150} />
        <Tooltip formatter={(v: number) => `${v > 0 ? "+" : ""}${num(v, 2)}%`} />
        <Legend verticalAlign="top" />
        <ReferenceLine x={0} stroke="var(--ink)" />
        <Bar dataKey="normal" name="Normal limit" fill="#7BC8A4" radius={[0, 4, 4, 0]} isAnimationActive={false} />
        <Bar dataKey="reduced" name="Reduced limit" fill="#0F766E" radius={[0, 4, 4, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ----------------------------------------------------------------- Scenario */
export function LimitChart({ slots, compare }: { slots: { slot: number; limit_normal_kw: number; limit_reduced_kw: number; limit_kw: number }[]; compare: boolean }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={withEnd(slots)} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        {timeAxis()}
        <YAxis domain={[0, 60]} label={{ value: "kW", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={tipLabel} formatter={(v: number) => `${v} kW`} />
        <Legend />
        {reducedWindow()}
        <ReferenceLine y={54.9} stroke={MUTED} strokeDasharray="2 4" label={{ value: "all GPUs at 100% = 54.9 kW", fontSize: 10, fill: MUTED, position: "insideTopLeft" }} />
        {compare ? (
          <>
            <Line type="stepAfter" dataKey="limit_normal_kw" name="Normal" stroke={MUTED} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line type="stepAfter" dataKey="limit_reduced_kw" name="Reduced" stroke={DANGER} strokeDasharray="6 4" strokeWidth={2} dot={false} isAnimationActive={false} />
          </>
        ) : (
          <Line type="stepAfter" dataKey="limit_kw" name="Power limit" stroke={DANGER} strokeDasharray="6 4" strokeWidth={2} dot={false} isAnimationActive={false} />
        )}
      </LineChart>
    </ResponsiveContainer>
  );
}

export function ScenarioCarbon({ slots }: { slots: { slot: number; carbon_actual: number; carbon_forecast: number }[] }) {
  const min = slots.reduce((a, b) => (b.carbon_actual < a.carbon_actual ? b : a), slots[0]);
  const max = slots.reduce((a, b) => (b.carbon_actual > a.carbon_actual ? b : a), slots[0]);
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={withEnd(slots)} margin={{ top: 16, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        {timeAxis()}
        <YAxis domain={[200, 620]} label={{ value: "gCO₂/kWh", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={tipLabel} formatter={(v: number) => `${num(v, 0)} g/kWh`} />
        <Legend />
        <ReferenceLine x={min.slot + 0.5} stroke="#009E73" strokeDasharray="2 3" label={{ value: `cleanest ${slotClock(min.slot)}`, fontSize: 10, fill: "#009E73", position: "insideBottom" }} />
        <ReferenceLine x={max.slot + 0.5} stroke={DANGER} strokeDasharray="2 3" label={{ value: `dirtiest ${slotClock(max.slot)}`, fontSize: 10, fill: DANGER, position: "insideTop" }} />
        <Line type="stepAfter" dataKey="carbon_actual" name="Actual" stroke="var(--ink)" strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line type="stepAfter" dataKey="carbon_forecast" name="Forecast" stroke={MUTED} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function DemandChart({ slots }: { slots: { slot: number; urgent_actual: number; urgent_forecast: number; flex_actual: number; flex_forecast: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <ComposedChart data={withEnd(slots)} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        {timeAxis()}
        <YAxis label={{ value: "WU / slot", angle: -90, position: "insideLeft", fontSize: 11 }} />
        <Tooltip labelFormatter={tipLabel} formatter={(v: number) => `${num(v, 1)} WU`} />
        <Legend />
        <Area type="stepAfter" dataKey="urgent_actual" name="Urgent (actual)" stroke="#1E3A8A" fill="#3B82F6" fillOpacity={0.25} isAnimationActive={false} />
        <Line type="stepAfter" dataKey="urgent_forecast" name="Urgent (forecast)" stroke="#1E3A8A" strokeDasharray="5 4" dot={false} isAnimationActive={false} />
        <Line type="stepAfter" dataKey="flex_actual" name="Flexible (actual)" stroke={WARNING} strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line type="stepAfter" dataKey="flex_forecast" name="Flexible (forecast)" stroke={WARNING} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}
