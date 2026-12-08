// Tutorial content: one entry per page. Used by the Tutorial page and by the per-page "Guide" side panel,
// so both always say the same thing. Each element: what you see, how to use/read it, and why it exists.

export interface TutorialElement {
  name: string;
  what: string;   // what it shows
  how: string;    // how to use it / how to read it
  why: string;    // why it is there
}

export interface TutorialPage {
  id: string;
  path: string;            // route of the page (for "Open this page" and matching the current URL)
  title: string;
  purpose: string;         // one-sentence purpose
  tryThis: string[];       // a short hands-on exercise
  elements: TutorialElement[];
}

export const TUTORIAL: TutorialPage[] = [
  {
    id: "overview",
    path: "/",
    title: "Overview",
    purpose: "A 30-second summary of the whole project: the headline results of the scheduler study and of the parallel runner.",
    tryThis: [
      "Read the five cards left to right: they answer 'did VoltBalance save CO₂ without breaking any promise, and how fast was the parallel runner?'.",
      "Hover the small ⓘ icons on the cards to see exactly how each number is computed.",
      "Click 'Run a simulation' to go to the Run Simulator.",
    ],
    elements: [
      { name: "CO₂ vs FIFO card", what: "How much less CO₂ VoltBalance emitted than the FIFO baseline under the reduced power limit (mean of 5 seeds).",
        how: "A negative number is good: −33.7 % means one third less CO₂.", why: "CO₂ is the main goal of the project; FIFO is the 'do nothing smart' reference." },
      { name: "Breaches card", what: "Average number of 30-minute slots in which VoltBalance went over the power limit.",
        how: "0 is the target. Hover the ⓘ to see FIFO's number for contrast.", why: "Saving CO₂ by breaking the limit would not count; this card proves it did not." },
      { name: "Urgent served / Jobs on time cards", what: "Share of live chat demand served in its slot, and training jobs finished by their deadline (out of 8).",
        how: "100 % and 8 / 8 mean every promise was kept.", why: "A green scheduler that drops chat replies or misses deadlines would be useless." },
      { name: "Best measured speedup card", what: "The largest speedup of the 40-run experiment grid, measured on this computer.",
        how: "4.03× means 8 workers finished the grid about four times faster than 1 worker.", why: "This is the parallel-computing result of the project." },
      { name: "Blue insight banners", what: "Sentences generated automatically from the latest results.",
        how: "Read them as the 'one-minute explanation' of the scheduler comparison.", why: "They are computed from the data, never typed by hand, so they cannot drift from the numbers." },
      { name: "CO₂ by scheduler chart", what: "Mean CO₂ per day for the four schedulers, normal vs reduced limit; whiskers show the spread over 5 seeds.",
        how: "Lower bars are better. Colours are fixed per scheduler on every page (orange FIFO, light blue Reactive, pink CADF, green VoltBalance).",
        why: "One picture of the main finding." },
      { name: "Speedup vs workers chart", what: "Measured speedup for 1, 2, 4 and 8 workers against the dashed ideal line (speedup = workers).",
        how: "The closer the green line is to the dashed line, the better the parallel efficiency. The dotted orange line marks the 6 physical cores.",
        why: "Shows both the gain and the gap to ideal that Parallel Lab explains." },
      { name: "How it works: every 30 minutes", what: "The 4-step cycle Predict → Plan → Apply → Measure.",
        how: "Every scheduler runs inside this loop 48 times per simulated day.", why: "It is the method from our proposal (Figure 2)." },
    ],
  },
  {
    id: "scenario",
    path: "/scenario",
    title: "Scenario",
    purpose: "The simulated world every scheduler faces: the GPUs, the power limit, the carbon intensity, the demand and the eight training jobs.",
    tryThis: [
      "Switch between Normal and Reduced and watch the power-limit chart drop to 30 kW at 17:00.",
      "Change the seed: demand, carbon noise and job sizes change slightly, the shape stays the same.",
      "Read the Assumptions table at the bottom: these are the values we chose ourselves.",
    ],
    elements: [
      { name: "Normal / Reduced switch and Seed selector", what: "Choose which power condition and which random seed (1–5) to display.",
        how: "Reduced = 45 kW all day except 30 kW from 17:00 to 21:00. Each seed is one random variation of the same day.",
        why: "Results are averaged over 5 seeds so that one lucky day cannot decide the comparison." },
      { name: "GPU inventory table", what: "The 192 GPUs: 32 H100, 64 A100, 96 L4 with power, idle power and throughput.",
        how: "WU/kW shows efficiency: L4 does the most inference work per kilowatt, H100 the most work per GPU.",
        why: "GPU differences are one of the three facts the scheduler exploits." },
      { name: "Power levels table", what: "The three power caps: 100 %, 80 %, 60 % and the speed each keeps (1.00, 0.90, 0.75).",
        how: "At 60 % power a GPU still runs at 75 % speed, so it does more work per kWh.", why: "Lower power levels are the 'gentle' way to save energy." },
      { name: "Power limit chart", what: "The maximum power the cluster may draw in each 30-minute slot.",
        how: "Tick 'compare' to overlay normal and reduced. The grey band is the reduced window 17:00–21:00.", why: "Going above this line is a breach." },
      { name: "Carbon intensity chart", what: "Grams of CO₂ per kWh for each slot: actual (solid) and the forecast schedulers see (dashed).",
        how: "The cleanest and dirtiest slots are marked. Midday is clean (solar), the evening is dirtiest.", why: "The same work emits about twice as much CO₂ in the evening as at midday." },
      { name: "Inference demand chart", what: "Urgent (live chat) and flexible (background) work per slot, actual and forecast.",
        how: "Urgent peaks 18:00–21:00 — exactly when power is lowest and carbon highest.", why: "This overlap is what makes the reduced scenario hard." },
      { name: "Training jobs table and timeline", what: "The 8 jobs with release time, deadline, work, max GPUs and allowed GPU types; bars show each job's window.",
        how: "A job may run anywhere inside its bar; it must finish before the bar ends.", why: "The windows give the scheduler freedom to move work to clean hours." },
      { name: "Assumptions table", what: "Every value we assumed and why.", how: "Use it to answer 'where do these numbers come from?'.",
        why: "Honesty: the assignment requires assumptions to be labelled." },
    ],
  },
  {
    id: "run",
    path: "/run",
    title: "Run Simulator",
    purpose: "Run one simulated day yourself for any scheduler, power condition and seed, and watch it progress live.",
    tryThis: [
      "Choose FIFO, Reduced, seed 7 and click Run simulation: it finishes in about 2 seconds with red breaches.",
      "Now choose VoltBalance, Reduced, seed 7: watch the slot counter climb to 48/48 (about 30 seconds).",
      "Open 'Advanced' and set Ablation = no_power_levels to see how much CO₂ rises without power capping.",
    ],
    elements: [
      { name: "Scheduler buttons", what: "FIFO, Reactive, CADF or VoltBalance.", how: "Pick one; the coloured dot is the scheduler's colour used on every chart.",
        why: "Lets you compare the four schedulers on the same day." },
      { name: "Power condition and Seed", what: "Normal or Reduced limit; seed 1–1000.", how: "Same seed = same workload for every scheduler, so comparisons are fair.",
        why: "Seeds 1–5 are the official ones; other seeds test new random days." },
      { name: "Advanced (VoltBalance only)", what: "Horizon H (slots planned ahead), solver time limit, MIP gap, HiGHS threads, ablation switch.",
        how: "Defaults: H = 8 (4 hours), 20 s, 1 %, 1 thread, full. Change one at a time to see its effect.",
        why: "Shows how each design choice of the optimisation affects the result." },
      { name: "Run simulation button", what: "Starts the run on the server.",
        how: "Disabled while another batch is running (the top bar then says 'Running'). Hidden in Reviewer mode.",
        why: "Only one job runs at a time so that timings are not disturbed." },
      { name: "Progress panel", what: "Live status of the run: 'Slot n/48', streamed from the server.",
        how: "When it finishes, the Run Detail page opens automatically.", why: "Long VoltBalance runs need visible progress." },
      { name: "Recent runs list", what: "The last single runs, with CO₂ and status.", how: "Click one to open its Run Detail.", why: "Quick access to what you just ran." },
    ],
  },
  {
    id: "run-detail",
    path: "/runs/",
    title: "Run Detail",
    purpose: "Everything about one simulated day: the score cards, how power compared with the limit, the schedule the scheduler chose, the training jobs and the solver log.",
    tryThis: [
      "Open a FIFO reduced run: find the red areas on the Power vs limit chart (breaches).",
      "Open a VoltBalance reduced run and use 'Compare with…' to overlay FIFO's power line.",
      "In the Training jobs chart, find a job that pauses (hatched) and resumes (⟳).",
    ],
    elements: [
      { name: "Metric cards", what: "CO₂, energy, energy per useful work, jobs on time, urgent served, breaches, restarts, solver time.",
        how: "Hover a card to see its formula.", why: "The full score of this run." },
      { name: "Compare with… / Export CSV", what: "Overlay another scheduler's power line for the same seed and condition; download the 48-slot data.",
        how: "Pick a scheduler from the dropdown; its dashed line appears on the power chart.", why: "Side-by-side evidence of behaviour, not just scores." },
      { name: "Power vs limit chart", what: "Cluster power in each slot (filled area) and the power limit (red dashed line).",
        how: "Red areas above the line are breaches. The grey band is the reduced window.", why: "The clearest proof of whether a scheduler respects the limit." },
      { name: "Carbon intensity and CO₂ per slot", what: "Top: the grid's carbon intensity. Bottom: CO₂ this schedule emitted in each slot.",
        how: "A good scheduler has small bars when carbon is high.", why: "Shows carbon shifting in action." },
      { name: "Chosen schedule", what: "How many GPUs were active in each slot, by GPU type (colour) and power level (opacity); grey = idle. Toggle 'by workload' for urgent / flexible / training.",
        how: "Lighter shades = GPUs running at 80 % or 60 % power.", why: "Shows the actual decisions: which GPUs and which power levels." },
      { name: "Training jobs chart (Gantt)", what: "One row per job across the day: filled = running, hatched = paused, ⟳ = restart, red bar = deadline, ✓ = finished on time.",
        how: "Hover a row for its release, deadline, work and restarts.", why: "Shows whether deadlines were met and when work was moved." },
      { name: "Service chart", what: "Urgent demand vs urgent served (should overlap), flexible backlog and flexible work waiting more than 3 hours.",
        how: "Gaps between demand and served would mean dropped chat replies.", why: "Proves the service promises were kept." },
      { name: "Solver log (VoltBalance only)", what: "One row per slot: solver status, objective, gap, solve time, branch-and-bound nodes, model size.",
        how: "'optimal' = the solver reached the 1 % gap. A 'fallback' would mean the CADF plan was used.", why: "Transparency about the optimisation behind every decision." },
    ],
  },
  {
    id: "compare",
    path: "/compare",
    title: "Compare Schedulers",
    purpose: "The scheduler study in one page: mean ± standard deviation over 5 seeds for 4 schedulers × 2 power conditions, with charts.",
    tryThis: [
      "Switch between Normal limit and Reduced limit above the table.",
      "Tick 'show per-seed values' and open one run from the table.",
      "Check the paired CO₂ table: VoltBalance's change vs the best baseline on every seed.",
    ],
    elements: [
      { name: "Batch selector and CSV button", what: "Choose which stored 40-run grid to show; download its comparison table.",
        how: "The official grid is b-20261128-171340-20c53e.", why: "Every number traces back to a stored batch." },
      { name: "Start a new 40-run grid", what: "Runs all 40 experiments (4 schedulers × 2 conditions × 5 seeds) with the chosen number of workers.",
        how: "Workers 4, dynamic queue, given order is the standard. Takes about 1.5 minutes. Hidden in Reviewer mode.",
        why: "A live proof that the parallel runner works." },
      { name: "Status, PASS badge and insight banners", what: "Batch status, the correctness check against the serial reference, and auto-generated findings.",
        how: "PASS = every run identical to the serial run.", why: "Parallel results are only trusted when verified." },
      { name: "Comparison table", what: "Every metric as mean ± std for the four schedulers.",
        how: "Bold = best value in that column. Click a column header to sort.", why: "The main result table (Table 1 of the report)." },
      { name: "Metric charts", what: "CO₂, energy per useful work, jobs on time, urgent service, breaches and run time per scheduler and condition.",
        how: "Whiskers show variation across seeds. Run time explains why VoltBalance tasks are long.", why: "Each chart answers one question at a glance." },
      { name: "Paired CO₂ table", what: "For each seed: VoltBalance's CO₂ vs the best baseline of that same seed.",
        how: "Negative percentages on every row = VoltBalance wins consistently.", why: "Shows the improvement is not an average effect of one lucky seed." },
    ],
  },
  {
    id: "parallel",
    path: "/parallel",
    title: "Parallel Lab",
    purpose: "The parallel-computing showcase: the same 40 independent experiments run with 1, 2, 4 and 8 worker processes, timed, verified and explained.",
    tryThis: [
      "Read the Results table: speedup and efficiency for each number of workers.",
      "In Worker Gantt, switch p = 4 to p = 8 and see the long green bars (VoltBalance runs) causing a tail.",
      "Pick the static benchmark (bm-20261128-180207-74d13a) in the dropdown: all long runs land on one worker.",
    ],
    elements: [
      { name: "Machine panel", what: "CPU model, physical and logical cores, RAM, OS and library versions of the computer that ran the benchmark.",
        how: "An orange warning appears when workers exceed physical cores (oversubscription).", why: "A speedup only means something next to the machine that produced it." },
      { name: "Start benchmark", what: "Runs the grid with each selected worker count, several repetitions, after a serial reference.",
        how: "Takes about 45 minutes for 1, 2, 4, 8 × 3 reps. For report numbers use the CLI with the server stopped.",
        why: "Repetitions and a serial reference make the timing trustworthy." },
      { name: "Results table", what: "For each worker count p: clean repetitions, mean time T(p), std, speedup S(p) = T(1)/T(p), efficiency E(p) = S(p)/p, Karp–Flatt serial fraction, imbalance, verify.",
        how: "Hover 'Clean reps' to see the raw mean including trials flagged as stalled by the laptop.", why: "The core PDC result (Table 9 of the report)." },
      { name: "Speedup chart", what: "Measured speedup with error bars against the dashed ideal line; orange line = physical cores.",
        how: "The gap to the ideal line is explained in the panel at the bottom.", why: "Visual answer to 'how much faster?'." },
      { name: "Efficiency chart", what: "How much of each worker was really used; lighter bar = more workers than physical cores.",
        how: "100 % = perfect; ours drops at 8 workers.", why: "Shows diminishing returns." },
      { name: "Worker Gantt", what: "One row per worker process; each bar is one complete experiment, coloured by scheduler.",
        how: "Choose p and repetition. Gaps at the end of a row = idle time; the dashed line = total wall time T(p).",
        why: "Shows load balancing: which worker ran what, and why some sat idle." },
      { name: "Correctness panel", what: "Whether every trial produced results identical to the serial reference (metric hash per run).",
        how: "Green = 40/40 identical in every trial.", why: "Parallelism must not change answers." },
      { name: "How the shared queue works", what: "A diagram of the design and the four reasons speedup is below ideal: Amdahl's law, load imbalance, overhead, oversubscription.",
        how: "Use it to explain the results in the viva.", why: "Connects the measurements to course concepts." },
    ],
  },
  {
    id: "ablation",
    path: "/ablation",
    title: "Ablation Study",
    purpose: "Which part of VoltBalance matters most: each feature is turned off on its own and the change against the full scheduler is measured.",
    tryThis: [
      "Find the longest bar in the ΔCO₂ chart: that feature saves the most carbon.",
      "In the table, compare 'Jobs on time' for '− pausing' with the full scheduler.",
    ],
    elements: [
      { name: "Start ablation batch", what: "Runs 5 variants × 2 conditions × 5 seeds = 50 VoltBalance runs.",
        how: "Takes about 3 minutes with 6 workers. Hidden in Reviewer mode.", why: "Each variant removes exactly one feature." },
      { name: "ΔCO₂ chart", what: "How much more CO₂ each variant emits than full VoltBalance, for both conditions.",
        how: "Bigger bar = that feature matters more. Positive = worse without it.", why: "Ranks the features by their carbon value." },
      { name: "All metrics table", what: "CO₂, energy, deadlines, urgent service, flexible service, breaches, restarts and run time per variant.",
        how: "Look beyond CO₂: '− pausing' saves less carbon but misses many deadlines.", why: "A feature can matter for promises, not only for CO₂." },
      { name: "The four switches", what: "− power levels (only 100 %), − carbon awareness (flat carbon), − look-ahead (plan 1 slot), − pausing (jobs cannot stop).",
        how: "They are the same switches as 'Ablation' in the Run Simulator.", why: "Required by our proposal: turn off one feature at a time." },
    ],
  },
  {
    id: "history",
    path: "/history",
    title: "History",
    purpose: "Every run, batch and benchmark ever stored, with filters, exports and links.",
    tryThis: [
      "Open the Benchmarks tab and click a benchmark to open it in Parallel Lab.",
      "In Runs, filter by scheduler = voltbalance and condition = reduced.",
    ],
    elements: [
      { name: "Runs / Batches / Benchmarks tabs", what: "Three lists of stored results.", how: "A batch is one execution of a task list; a benchmark is many batches with different worker counts.",
        why: "Traceability: every number in the report can be found again." },
      { name: "Filters and search", what: "Filter by scheduler, condition, kind and status, or search by id.", how: "Kinds: single, grid, ablation, bench_ref (serial reference), bench_trial.",
        why: "Quickly find the official batches." },
      { name: "Action buttons", what: "Export CSV (download icon) and Delete (bin icon, asks for confirmation).", how: "Delete is hidden in Reviewer mode.",
        why: "Manage and share results." },
    ],
  },
  {
    id: "about",
    path: "/about",
    title: "Methodology & About",
    purpose: "The 'why' behind everything: the problem, the system overview, the 4-step cycle, the four schedulers, the MILP, the parallel design, assumptions and references.",
    tryThis: [
      "Expand 'Formal model' under section 5 to see the MILP objective and constraints.",
      "Read section 6: the comparison of existing parallel solutions from Assignment 2 and why we chose ProcessPoolExecutor.",
    ],
    elements: [
      { name: "System overview diagram", what: "Inputs (power limit, carbon, job queue) → smart scheduler → actions (place jobs, set power level, pause/resume), with the feedback loop.",
        how: "Read left to right.", why: "Figure 1 of our proposal." },
      { name: "Scheduler cards", what: "Three key points per scheduler.", how: "Card colours match the scheduler colours on every chart.", why: "Quick reference for the comparison." },
      { name: "Existing solutions table", what: "Process pool, mpi4py.futures, Ray Tune and HiGHS threads compared.",
        how: "Published figures are related work, never our results.", why: "Justifies the parallel design (Assignment 2)." },
      { name: "Assumptions, references, team", what: "Scope and limitations, the 12 references and the team.", how: "Cite from here in the viva.", why: "Academic honesty and context." },
    ],
  },
];

/** Interface pieces that appear on many pages. */
export const COMMON_ELEMENTS: TutorialElement[] = [
  { name: "Sidebar", what: "Links to every page; the highlighted one is where you are.", how: "On a narrow screen it shrinks to icons.", why: "Navigation." },
  { name: "Mode badge (top bar)", what: "'Experimenter' (full access) or 'Reviewer (read-only)'.", how: "Reviewer mode hides every Run, Edit and Delete control; exports still work.",
    why: "Lets the teacher explore safely without starting long jobs." },
  { name: "Runner status (top bar)", what: "'Runner idle' or 'Running: grid 17/40'.", how: "Only one batch can run at a time; Run buttons are disabled while it runs.",
    why: "Two batches at once would disturb each other's timings." },
  { name: "Cores badge (top bar)", what: "Logical and physical cores of the server's CPU.", how: "Compare with the worker counts on Parallel Lab.", why: "Explains oversubscription at 8 workers." },
  { name: "Guide for this page button", what: "Opens this tutorial for the page you are on, in a side panel.", how: "Click it on any page; close with ✕ or Esc.", why: "Help exactly where you need it." },
  { name: "Moon / sun button", what: "Switches dark and light theme.", how: "Your choice is remembered in this browser.", why: "Comfort and projector readability." },
  { name: "Chart toolbar", what: "Three small buttons on each chart: picture = download PNG, arrow = download CSV of the chart's data, corners = fullscreen.",
    how: "Use PNGs for slides and CSVs for your own analysis.", why: "Every result can be exported." },
  { name: "Status pills", what: "done (green), running (teal), failed (red), cancelled (grey).", how: "Shown next to runs, batches and benchmarks.", why: "State at a glance." },
  { name: "PASS / FAIL badges", what: "Whether parallel results are identical to the serial reference.", how: "PASS = all metric hashes match.", why: "The correctness check of the parallel runner." },
  { name: "Scheduler colours", what: "Orange FIFO, light blue Reactive, pink CADF, green VoltBalance — on every chart.",
    how: "Lines also differ by dash style and markers, so colour-blind readers can tell them apart.", why: "Consistency across the whole site." },
  { name: "Tables", what: "Sortable tables with a CSV button.", how: "Click a header to sort; bold values are the best in their column.", why: "Look up exact numbers." },
];

export const GLOSSARY: [string, string][] = [
  ["Slot", "One 30-minute period; a simulated day has 48 slots (slot 34 = 17:00)."],
  ["Work unit (WU)", "The work one A100 GPU at 100 % power does in one slot."],
  ["Power level", "Running a GPU at 100 %, 80 % or 60 % of its rated power; lower levels give more work per kWh."],
  ["Breach", "A slot in which the cluster drew more power than the limit."],
  ["Carbon intensity", "Grams of CO₂ emitted per kWh of electricity at that hour."],
  ["Urgent / flexible / training", "Live chat (never paused) / background work (may wait 3 h) / long jobs with a deadline (may pause, 5 WU restart cost)."],
  ["MILP", "Mixed-Integer Linear Programming: the optimisation VoltBalance solves with the HiGHS solver every 30 minutes."],
  ["Rolling horizon", "Plan 4 hours ahead, apply only the next 30 minutes, measure, re-plan."],
  ["Seed", "A number that fixes the random variation of a day; every scheduler sees the same day for the same seed."],
  ["Batch / grid", "One execution of a list of experiments; the main grid is 40 runs."],
  ["Worker", "A separate Python process that runs complete experiments in parallel."],
  ["Speedup S(p)", "T(1) ÷ T(p): how many times faster p workers are than 1."],
  ["Efficiency E(p)", "S(p) ÷ p: how much of each worker was really used."],
  ["Karp–Flatt e(p)", "The experimentally measured serial fraction; growing with p means overhead or imbalance grows."],
  ["Imbalance", "Busiest worker's busy time ÷ average busy time; 1.00 is perfect."],
  ["Oversubscription", "More workers than physical cores, so workers share cores and slow down."],
  ["Verify / metrics hash", "A fingerprint of a run's results; PASS when every parallel run's fingerprint equals the serial one."],
];

export function tutorialFor(pathname: string): TutorialPage | undefined {
  if (pathname.startsWith("/runs/")) return TUTORIAL.find((t) => t.id === "run-detail");
  if (pathname === "/") return TUTORIAL.find((t) => t.id === "overview");
  return TUTORIAL.filter((t) => t.path !== "/" && t.path !== "/runs/")
    .find((t) => pathname === t.path || pathname.startsWith(t.path + "/"));
}
