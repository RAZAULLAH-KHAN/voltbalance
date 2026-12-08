// Design tokens from docs 05 §2.1. Scheduler colours: Okabe–Ito (colour-blind safe, validated) + marker/dash
// so identity never depends on colour alone (NFR-10).
export const SCHEDULERS = ["fifo", "reactive", "cadf", "voltbalance"] as const;
export type SchedulerName = (typeof SCHEDULERS)[number];

export const SCHED_LABEL: Record<string, string> = {
  fifo: "FIFO",
  reactive: "Reactive",
  cadf: "CADF",
  voltbalance: "VoltBalance",
};
export const SCHED_COLOR: Record<string, string> = {
  fifo: "#E69F00",
  reactive: "#56B4E9",
  cadf: "#CC79A7",
  voltbalance: "#009E73",
};
export const SCHED_DASH: Record<string, string | undefined> = {
  fifo: undefined,
  reactive: "6 3",
  cadf: "2 3",
  voltbalance: undefined,
};
export const SCHED_SHAPE: Record<string, "circle" | "square" | "triangle" | "diamond"> = {
  fifo: "circle",
  reactive: "square",
  cadf: "triangle",
  voltbalance: "diamond",
};
export const GPU_COLOR: Record<string, string> = { H100: "#1E3A8A", A100: "#3B82F6", L4: "#93C5FD" };
export const LEVEL_OPACITY: Record<string, number> = { "1.0": 1, "0.8": 0.7, "0.6": 0.45 };
export const DANGER = "#B91C1C";
export const SUCCESS = "#15803D";
export const WARNING = "#B45309";
export const MUTED = "#64748B";
export const PRIMARY = "#0F766E";

export const ABL_LABEL: Record<string, string> = {
  full: "Full VoltBalance",
  no_power_levels: "− power levels",
  no_carbon: "− carbon awareness",
  no_lookahead: "− look-ahead (H = 1)",
  no_pausing: "− pausing",
};
