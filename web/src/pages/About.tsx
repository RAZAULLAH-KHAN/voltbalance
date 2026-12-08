import { DataTable } from "../components/ui";
import { SCHED_COLOR } from "../theme/colors";
import { Cycle } from "./Overview";

const SCHEDS = [
  ["fifo", "FIFO (baseline)", ["Arrival order; training is non-preemptive", "Every GPU at 100 %, fastest GPUs first", "Ignores the power limit and carbon: breaches are recorded"]],
  ["reactive", "Reactive (baseline)", ["FIFO allocation + a throttle ladder", "Cuts power only after a measured breach", "Relaxes one step when power ≤ 90 % of the limit"]],
  ["cadf", "Carbon-aware deadline-first", ["Urgent first on efficient GPUs, training by earliest deadline", "Defers slack-rich training out of dirty hours", "Greedy power check: gentle options first"]],
  ["voltbalance", "VoltBalance (proposed MILP)", ["Rolling 4 h horizon, re-planned every 30 min", "HiGHS minimises CO₂ s.t. limit, urgent, deadlines, delay", "Chooses GPU type, power level, delay and pause together"]],
] as const;

const SOLUTIONS = [
  { s: "Python process pool [1]", d: "One full run per process on one computer", m: "Main process sends tasks and collects results", e: "Multiple cores supported; data copying and RAM costs" },
  { s: "mpi4py.futures [2], [3]", d: "One full run per worker on one or more computers", m: "Main and workers send messages through MPI", e: "1.4–3.7× higher task throughput in cited small-task tests; MPI setup" },
  { s: "Ray Tune [4], [5]", d: "One trial per worker; local or networked", m: "Controller assigns trials and collects status", e: "1,000-trial test on 16 machines; coordination overhead" },
  { s: "HiGHS [6], [7]", d: "Parts of one optimisation search on threads", m: "Threads share search information", e: "Thread count may help, but memory access limits gains" },
];

const REFS = [
  "Python Software Foundation, “concurrent.futures: ProcessPoolExecutor,” official Python documentation.",
  "M. Rogowski et al., “mpi4py.futures: MPI-Based Asynchronous Task Execution for Python,” IEEE TPDS, vol. 34, no. 2, pp. 611–622, 2023.",
  "MPI for Python, “mpi4py.futures,” official documentation.",
  "Ray Project, “A Guide to Parallelism and Resources for Ray Tune,” official documentation.",
  "Ray Project, “Scalability and Overhead Benchmarks for Ray Tune,” official benchmarks.",
  "HiGHS Project, “Parallelism,” official documentation.",
  "Q. Huangfu and J. A. J. Hall, “Parallelizing the dual revised simplex method,” Math. Prog. Computation, vol. 10, pp. 119–142, 2018.",
  "A. Radovanović et al., “Carbon-aware computing for datacenters,” IEEE Trans. Power Systems, vol. 38, no. 2, 2023.",
  "P. Wiesner et al., “Let’s wait awhile: How temporal workload shifting can reduce carbon emissions in the cloud,” Middleware 2021.",
  "D. Patterson et al., “Carbon emissions and large neural network training,” arXiv:2104.10350, 2021.",
  "J. Gu et al., “Tiresias: A GPU cluster manager for distributed deep learning,” USENIX NSDI 2019.",
  "NVIDIA Corporation, H100, A100 and L4 Tensor Core GPU datasheets.",
];

export default function About() {
  return (
    <div className="stack">
      <div className="page-head"><div><h1>Methodology &amp; About</h1><p>VoltBalance (formerly GreenSched) · CSC-440 Parallel and Distributed Computing · Namal University, Mianwali</p></div></div>
      <div className="card">
        <h2>1. The problem</h2>
        <p>AI services run on large GPU clusters. The building or utility sets a power limit that can drop during the day (e.g. the evening peak), and grid electricity is cleaner at some hours than others. GPUs differ: H100 is fast but power-hungry, L4 is slow but very efficient, A100 sits in between.</p>
        <p><b>Research question:</b> can a scheduler that plans ahead using the power limit, carbon level and GPU differences reduce CO₂ while keeping urgent services fast and finishing all training jobs on time?</p>
        <p><b>PDC question:</b> every experiment (scheduler × power condition × seed) is an independent simulation, and the MILP makes some of them slow. Running them in parallel with a shared task queue should cut the R × t serial time.</p>
      </div>
      <div className="card">
        <h2>2. System overview</h2>
        <svg viewBox="0 0 760 230" width="100%" role="img" aria-label="scheduler overview">
          <defs><marker id="a2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" fill="var(--muted)" /></marker></defs>
          {["Power limit", "Carbon level", "Job queue"].map((t, i) => (
            <g key={t}><rect x={10} y={20 + i * 65} width={150} height={48} rx={8} fill="var(--surface-2)" stroke="var(--border)" /><text x={85} y={49 + i * 65} textAnchor="middle" fontSize={13} fill="var(--ink)">{t}</text>
              <line x1={160} y1={44 + i * 65} x2={298} y2={110} stroke="var(--muted)" markerEnd="url(#a2)" /></g>
          ))}
          <rect x={300} y={70} width={170} height={80} rx={10} fill="var(--primary)" /><text x={385} y={106} textAnchor="middle" fontSize={14} fontWeight={700} fill="white">Smart scheduler</text>
          <text x={385} y={126} textAnchor="middle" fontSize={11} fill="white">GPU type · power level · wait</text>
          {["Place jobs", "Set power level (100/80/60 %)", "Pause / resume, delay flexible"].map((t, i) => (
            <g key={t}><rect x={560} y={20 + i * 65} width={190} height={48} rx={8} fill="var(--warning-soft)" stroke="var(--border)" /><text x={655} y={49 + i * 65} textAnchor="middle" fontSize={12} fill="var(--ink)">{t}</text>
              <line x1={470} y1={110} x2={558} y2={44 + i * 65} stroke="var(--muted)" markerEnd="url(#a2)" /></g>
          ))}
          <path d="M655 182 C 600 225, 420 225, 385 152" fill="none" stroke="var(--primary)" strokeDasharray="5 4" markerEnd="url(#a2)" />
          <text x={520} y={224} textAnchor="middle" fontSize={11} fill="var(--primary)">feedback: measured power, served requests, job progress</text>
        </svg>
      </div>
      <div className="card"><h2>3. The 4-step cycle (every 30 minutes, 48 times per day)</h2><Cycle /></div>
      <div className="card">
        <h2>4. The four schedulers</h2>
        <div className="grid g4">
          {SCHEDS.map(([k, t, bullets]) => (
            <div key={k} className="card" style={{ borderTop: `4px solid ${SCHED_COLOR[k]}` }}>
              <h3>{t}</h3><ul className="tight">{bullets.map((b) => <li key={b}>{b}</li>)}</ul>
            </div>
          ))}
        </div>
      </div>
      <div className="card">
        <h2>5. The VoltBalance MILP</h2>
        <p>In plain words: choose integer GPU counts per (workload, GPU type, power level) for the next 8 slots so that total CO₂ is as low as possible, while power stays under the limit in every slot, urgent demand (+10 % margin) is served, every GPU runs one power level, flexible work waits at most 3 h, and every training job finishes by its deadline. Pausing costs restart work. Only the first slot of the plan is applied, then everything is re-planned with fresh measurements.</p>
        <details>
          <summary>Formal model</summary>
          <pre className="mono" style={{ whiteSpace: "pre-wrap", background: "var(--surface-2)", padding: 12, borderRadius: 8 }}>{`min  Σ_τ P_τ·Δ·Ĉ_τ/1000 + w_B ΣB_τ + w_R Σz_jτ + 1000(ΣeU+ΣeP) + 100 ΣeD + 10 ΣeF + ε ΣP_τΔ
s.t. C1  Σ_l (u+f+Σ_j x)_{g,l,τ} ≤ N_g                       one level per GPU
     C2  P_τ = [Σ_g I_g N_g + Σ_{g,l}(P_g·l − I_g)·n_{g,l,τ}]/1000
     C3  P_τ ≤ Λ_τ + eP_τ                                     power limit
     C4  Σ r^I_g σ_l u_{g,l,τ} + eU_τ ≥ 1.1·D̂U_τ               urgent served
     C5  B_τ ≥ B_{τ−1} + D̂F_τ − Σ r^I_g σ_l f_{g,l,τ}          flexible backlog
     C6  B_τ ≤ arrivals of the last 5 slots + eF_τ             delay ≤ 3 h (1 slot buffer)
     C7  y_jτ ≤ Σ x_{j,·,·,τ} ≤ M_j·y_jτ; y = 0 outside [a_j, d_j]
     C8  z_jτ ≥ y_jτ − y_j,τ−1                                 restart detection
     C9  Π_j = Σ r^T σ x − R Σ z (+R for the free first start)
     C10 Π_j ≤ W_j + r_max;   C11 Π_j + eD_j ≥ W_j if d_j in window
     C12 W_j − Π_j ≤ ρ·M_j·r_max·(d_j − end)                  per-job pace
     C12b Σ_{d_j≤D}(W_j − Π_j) ≤ ρ_c·Σ_{s=end+1..D} cap_s(Λ_s) + eA   shared, power-aware capacity`}</pre>
        </details>
      </div>
      <div className="card">
        <h2>6. Parallel design: existing solutions compared</h2>
        <DataTable rows={SOLUTIONS} cols={[{ key: "s", label: "Solution" }, { key: "d", label: "How work is divided" }, { key: "m", label: "Messages and coordination" }, { key: "e", label: "Evidence and main limit" }]} />
        <p className="caption" style={{ marginTop: 8 }}>Published figures are not VoltBalance results.</p>
        <p style={{ marginTop: 8 }}><b>Why ProcessPoolExecutor:</b> the 40 experiments are independent, coarse-grained (seconds each) and fit on one computer, so a process pool with one task per experiment (a shared queue) is the simplest design with no MPI setup or trial manager. HiGHS runs with one thread per worker so that threads do not compete with processes. MPI (several lab PCs) and HiGHS threading are optional, separate studies.</p>
      </div>
      <div className="card">
        <h2>7. Assumptions, scope and limitations</h2>
        <ul className="tight">
          <li>Everything is simulated: no real GPUs or data centre. Power/throughput values come from public specs plus assumptions (see the Scenario page).</li>
          <li>Workloads and carbon intensity are synthetic but shaped like real data, so results show what is possible, not exact real-world savings.</li>
          <li>The MILP has a solver limit, so plans are near-optimal (1 % gap). Official benchmark numbers use a deterministic node limit so CPU load cannot change results.</li>
          <li>Only the experiment runs use real CPU cores; measured speedups are specific to the machine shown on the Parallel Lab page.</li>
        </ul>
      </div>
      <div className="card">
        <h2>8. References</h2>
        <ol className="tight">{REFS.map((r) => <li key={r}>{r}</li>)}</ol>
      </div>
      <div className="card">
        <h2>9. Team</h2>
        <p>Razaullah Khan (NUM-BSCS-2023-28) · Ejaz Ahmed (NUM-BSCS-2023-02) · Instructor: Dr. Muzamil Ahmed · Course CSC-440 Parallel and Distributed Computing, Namal University, Mianwali.</p>
      </div>
    </div>
  );
}
