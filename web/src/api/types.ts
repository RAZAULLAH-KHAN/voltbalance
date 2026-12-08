// Mirrors the backend JSON shapes (voltbalance/runner/spec.py, storage/db.py, api/routes).
export interface Machine {
  hostname: string;
  cpu_model: string;
  physical_cores: number;
  logical_cores: number;
  ram_gb: number;
  os: string;
  python_version: string;
  versions: Record<string, string>;
}

export interface JobInfo {
  id: string;
  kind: string;
  status: string;
  done: number;
  total: number;
  started_at: number;
  finished_at: number | null;
  detail: Record<string, unknown>;
  error: string | null;
}

export interface SystemInfo {
  mode: "experimenter" | "reviewer";
  machine: Machine;
  busy: boolean;
  current_job: JobInfo | null;
}

export interface Run {
  id: string;
  batch_id: string;
  run_key: string;
  scheduler: string;
  power_condition: string;
  ablation: string;
  seed: number;
  status: string;
  co2_kg: number;
  energy_kwh: number;
  useful_work_wu: number;
  energy_per_wu: number;
  jobs_on_time: number;
  missed_deadlines: number;
  total_lateness_slots: number;
  urgent_service_pct: number;
  flexible_ontime_pct: number;
  avg_flex_delay_slots: number;
  breach_slots: number;
  breach_max_kw: number;
  breach_kwh: number;
  restarts: number;
  solver_timeouts: number;
  fallbacks: number;
  util_H100: number;
  util_A100: number;
  util_L4: number;
  runtime_s: number;
  solver_time_s: number;
  worker_pid: number;
  t_start: number;
  t_end: number;
  timeseries_path: string | null;
  metrics_hash: string;
  error: string | null;
  created_at: string;
  batch_kind?: string;
}

export interface JobRecord {
  job_id: string;
  release: number;
  deadline: number;
  work_wu: number;
  done_slot: number | null;
  on_time: boolean;
  lateness_slots: number;
  restarts: number;
  gpu_slots_H100: number;
  gpu_slots_A100: number;
}

export interface SolverEntry {
  slot: number;
  status: string;
  objective: number | null;
  mip_gap: number | null;
  solve_time_s: number;
  hit_time_limit: boolean;
  nodes?: number;
  n_vars?: number;
  n_int_vars?: number;
  n_constraints?: number;
}

export interface RunDetail extends Run {
  jobs: JobRecord[];
  solver_log: SolverEntry[];
}

export type SlotRecord = Record<string, number | string>;

export interface Batch {
  id: string;
  kind: string;
  grid_hash: string;
  backend: string;
  mode: string;
  task_order: string;
  workers: number;
  status: string;
  n_tasks: number;
  wall_time_s: number | null;
  verify_status: string | null;
  verify_detail?: Record<string, unknown>;
  created_at: string;
  finished_at: string | null;
  runs?: Run[];
  job?: JobInfo | null;
}

export interface CompareRow {
  power_condition: string;
  scheduler: string;
  n_seeds: number;
  [k: string]: number | string;
}

export interface BenchSummaryRow {
  workers: number;
  reps: number;
  mean_s: number;
  std_s: number;
  min_s: number;
  max_s: number;
  speedup: number;
  efficiency: number;
  karp_flatt: number | null;
  speedup_vs_serial: number | null;
  imbalance: number;
  verify: string;
  n_trials?: number;
  n_stalled?: number;
  mean_all_s?: number;
}

export interface Benchmark {
  id: string;
  created_at: string;
  finished_at: string | null;
  grid_hash: string;
  mode: string;
  task_order: string;
  reps: number;
  workers_list: number[];
  reference_batch_id: string | null;
  serial_wall_s: number | null;
  machine: Machine | null;
  status: string;
  summary: BenchSummaryRow[] | null;
  verify_status: string | null;
  note: string;
  trials: {
    workers: number;
    rep: number;
    batch_id: string;
    wall_time_s: number;
    busy_time_s: number;
    max_worker_busy_s: number;
    imbalance_ratio: number;
    verify_status: string;
  }[];
  warnings?: string[];
  reference?: { id: string; wall_time_s: number; timing_sensitive: string[] };
  job?: JobInfo | null;
}

export interface GanttBar {
  worker_pid: number;
  run_key: string;
  scheduler: string;
  start: number;
  end: number;
}

export interface Scenario {
  condition: string;
  seed: number;
  gpus: { type: string; count: number; tdp_w: number; idle_w: number; thr_infer: number; thr_train: number; wu_per_kw: number }[];
  totals: { gpus: number; max_kw: number; idle_kw: number };
  power_levels: { level: number; speed: number }[];
  slots: {
    slot: number;
    clock: string;
    limit_kw: number;
    limit_normal_kw: number;
    limit_reduced_kw: number;
    carbon_actual: number;
    carbon_forecast: number;
    urgent_actual: number;
    urgent_forecast: number;
    flex_actual: number;
    flex_forecast: number;
  }[];
  jobs: { id: string; release: number; deadline: number; work_wu: number; max_gpus: number; types: string[] }[];
  restart_cost_wu: number;
  max_delay_slots: number;
}

export interface ProgressEvent {
  type: string;
  run_key?: string;
  worker_pid?: number;
  t?: number;
  done?: number;
  total?: number;
  status?: string;
  slot?: number;
  of?: number;
  trial?: number | string;
  n_trials?: number;
  workers?: number;
  rep?: number;
  phase?: string;
  wall_time_s?: number;
  verify?: string;
  [k: string]: unknown;
}
