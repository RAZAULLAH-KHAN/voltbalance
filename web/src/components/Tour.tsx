import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

/**
 * Animated step-by-step tour for first-time visitors.
 * It only highlights existing elements and explains them; it never clicks or changes anything.
 * Starts automatically on the first visit, from the "Take the tour" button, or with ?tour=1 in the link.
 */

type Target = string | (() => Element | null);

interface Step {
  path?: string; // page the step lives on (the tour opens it)
  target?: Target; // element to highlight; none = message in the middle of the screen
  emoji: string;
  title: string;
  body: string;
}

const DONE_KEY = "vb-tour-done";
const START_EVENT = "vb-start-tour";

/** Ask the tour to start (used by the buttons). */
export function startTour() {
  window.dispatchEvent(new Event(START_EVENT));
}

/** Find the card whose heading starts with `text`. */
const card = (text: string) => () => {
  const hs = Array.from(document.querySelectorAll(".content .card h2, .content .card h3"));
  return hs.find((h) => (h.textContent ?? "").trim().startsWith(text))?.closest(".card") ?? null;
};
const nav = (to: string) => `.nav a[href="${to}"]`;

const STEPS: Step[] = [
  {
    path: "/", emoji: "👋", title: "Welcome to VoltBalance!",
    body: "This short tour (about 2 minutes) shows you what every part of this website does, in simple words. Press Next (or the → key) to go on. You can stop at any time with Skip.",
  },
  {
    path: "/", emoji: "💡", title: "What is this project about?",
    body: "Imagine a big computer room with 192 graphics cards (GPUs) running AI. The building only allows a certain amount of electricity, and electricity is cleaner at some hours than others. Our program decides which GPU does which job, and how fast, so that we pollute less, never use too much power and still finish all the work on time.",
  },
  {
    path: "/", target: ".sidebar .nav", emoji: "🧭", title: "The menu",
    body: "Each item here opens one page of the website. You can jump to any page at any time. The tour will now visit the most important ones for you.",
  },
  {
    path: "/", target: ".topbar .right", emoji: "📟", title: "The status bar",
    body: "This shows what the website is doing right now: the mode, whether experiments are running (\"Runner idle\" means nothing is running) and how many CPU cores this computer has. The moon button switches dark mode.",
  },
  {
    path: "/", target: '[data-tour="guide-btn"]', emoji: "📖", title: "Help on every page",
    body: "Not sure what you are looking at? Click \"Guide for this page\" on any page. A side panel opens and explains every box and chart of that page.",
  },
  {
    path: "/", target: ".content .cards", emoji: "🏆", title: "The main results at a glance",
    body: "These five cards are the final answer of the project: how much CO₂ (pollution) we saved compared with the simple method, how many times the power went over the limit, whether urgent users were served, whether training jobs finished on time, and how much faster the parallel runner is.",
  },
  {
    path: "/", target: card("CO₂ by scheduler"), emoji: "📊", title: "Who pollutes the least?",
    body: "Each colour is one scheduler (one way of deciding). A shorter bar means less CO₂. Our scheduler, VoltBalance, should have the shortest bar, especially in the \"reduced\" condition when the power limit drops in the evening.",
  },
  {
    path: "/", target: card("Speedup vs workers"), emoji: "🚀", title: "How much faster with more workers?",
    body: "We run 40 experiments. With 1 worker they run one after another; with 2, 4 or 8 workers they run at the same time. The dashed line is the perfect speed-up; our line shows the real one. PASS means the results are exactly the same as running them one by one.",
  },
  {
    path: "/", target: ".content .cycle", emoji: "🔄", title: "How the scheduler thinks",
    body: "Every 30 minutes it repeats 4 steps: Predict (guess the next 4 hours), Plan (decide who runs where), Apply (switch the GPUs) and Measure (check what really happened). Then it starts again with fresh information.",
  },
  {
    path: "/scenario", target: ".content .page-head .row", emoji: "🌆", title: "Scenario: the simulated day",
    body: "This page shows the day every scheduler has to handle. \"Normal\" keeps the same power limit all day; \"Reduced\" lowers it in the evening. The seed picks which random day you see: the same seed gives the same day to every scheduler, so the comparison is fair.",
  },
  {
    path: "/scenario", target: card("Power limit"), emoji: "⚡", title: "The power limit",
    body: "This is the most electricity the building lets us use. In the Reduced day it drops from 45 kW to 30 kW between 17:00 and 21:00 (the grey band), exactly when people use AI chat the most.",
  },
  {
    path: "/scenario", target: card("Carbon intensity"), emoji: "🏭", title: "How dirty is the electricity?",
    body: "Higher line = each unit of electricity causes more CO₂. A smart scheduler does work that can wait at the cleaner hours (low points) and avoids the dirty hours.",
  },
  {
    path: "/scenario", target: card("Training jobs"), emoji: "🧠", title: "The AI training jobs",
    body: "There are 8 training jobs. Each green bar shows when a job may start and its deadline. These jobs can be paused and resumed, but they must finish before their deadline.",
  },
  {
    path: "/run", target: card("New simulation"), emoji: "▶️", title: "Try it yourself",
    body: "Choose a scheduler, a power condition (Normal or Reduced) and a seed, then press \"Run simulation\". The computer simulates the whole day (48 half-hours) and then opens a page with all the charts for that run.",
  },
  {
    path: "/run", target: card("Recent runs"), emoji: "🗂️", title: "Your recent runs",
    body: "Every simulation you start appears here. Click one to open its detail page again. The number is the CO₂ of that day in kg.",
  },
  {
    path: "/compare", target: () => document.querySelector(".content .card .seg")?.closest(".card") ?? null, emoji: "📋", title: "The big comparison table",
    body: "Here all 4 schedulers are compared over 5 different days. Each row is a scheduler, each column is a score. Bold numbers are the best in that column. Switch between \"Normal limit\" and \"Reduced limit\" at the top. Tick \"show per-seed values\" to see every single run.",
  },
  {
    path: "/compare", target: card("Power-limit breaches"), emoji: "🚨", title: "Breaking the power limit",
    body: "A breach means the GPUs used more electricity than allowed in that half-hour. 0 is perfect. The simple method (FIFO) breaks the limit many times; VoltBalance plans ahead, so it does not.",
  },
  {
    path: "/parallel", target: card("Machine"), emoji: "🖥️", title: "Parallel Lab: the parallel computing part",
    body: "This page is about running the experiments in parallel. First it shows the computer we measured on, because speed results always depend on the machine (how many CPU cores it has).",
  },
  {
    path: "/parallel", target: card("Results (Table 2)"), emoji: "⏱️", title: "Speed results",
    body: "The same 40 experiments were run with 1, 2, 4 and 8 workers. Speedup = how many times faster than 1 worker. Efficiency = how well each worker was used. Verify PASS = the parallel answers are exactly the same as the normal answers.",
  },
  {
    path: "/parallel", target: card("Worker Gantt"), emoji: "🧑‍🍳", title: "Who did what, and when",
    body: "Each row is one worker; each bar is one experiment. It works like cashiers in a shop: every free cashier takes the next customer from one shared line. Long green bars are the slow VoltBalance experiments; empty space at the end means some workers finished early and waited.",
  },
  {
    path: "/ablation", target: card("ΔCO₂ vs full VoltBalance"), emoji: "🧪", title: "Which idea helps the most?",
    body: "We switch off one feature of VoltBalance at a time and see how much more CO₂ it causes. A bigger bar means that feature is more important.",
  },
  {
    path: "/history", target: ".content .page-head", emoji: "📚", title: "History",
    body: "Every run, batch and speed test ever done is saved here. You can open any of them again, so nothing is lost.",
  },
  {
    path: "/about", target: ".content .page-head", emoji: "🎓", title: "Methodology & About",
    body: "Here you find the full explanation: the problem, the 4 schedulers, the maths model, why we chose this parallel design, the references and the team.",
  },
  {
    path: "/", target: nav("/tutorial"), emoji: "📘", title: "Want more detail?",
    body: "The Tutorial page explains every single element of every page, with a glossary of words like CO₂, breach and speedup.",
  },
  {
    path: "/", target: '[data-tour="tour-btn"]', emoji: "🔁", title: "Watch this tour again",
    body: "You can restart this tour any time with this button.",
  },
  {
    path: "/", emoji: "🎉", title: "You are ready!",
    body: "That's everything. Start with the five result cards on this page, then explore. Have fun!",
  },
];

function resolve(t: Target | undefined): Element | null {
  if (!t) return null;
  try { return typeof t === "string" ? document.querySelector(t) : t(); } catch { return null; }
}

interface Box { top: number; left: number; width: number; height: number }
const PAD = 8;
const TIP_W = 380;

export function Tour() {
  const navTo = useNavigate();
  const loc = useLocation();
  const [active, setActive] = useState(false);
  const [i, setI] = useState(0);
  const [box, setBox] = useState<Box | null>(null);
  const [ready, setReady] = useState(false); // target found (or given up) for this step
  const tipRef = useRef<HTMLDivElement>(null);
  const [tipH, setTipH] = useState(220);
  const elRef = useRef<Element | null>(null);
  const step = STEPS[i];

  const begin = useCallback(() => { setI(0); setActive(true); }, []);
  const end = useCallback(() => {
    setActive(false);
    try { localStorage.setItem(DONE_KEY, "1"); } catch { /* private mode */ }
  }, []);

  // Auto-start on first visit, or when the link has ?tour=1; listen for the buttons.
  useEffect(() => {
    const forced = new URLSearchParams(window.location.search).get("tour") === "1";
    let seen = false;
    try { seen = localStorage.getItem(DONE_KEY) === "1"; } catch { /* private mode */ }
    const t = forced || !seen ? window.setTimeout(begin, 900) : undefined;
    window.addEventListener(START_EVENT, begin);
    return () => { window.clearTimeout(t); window.removeEventListener(START_EVENT, begin); };
  }, [begin]);

  // Open the step's page, then wait for its element to appear (data may still be loading).
  useEffect(() => {
    if (!active) return;
    setReady(false);
    setBox(null);
    elRef.current = null;
    if (step.path && loc.pathname !== step.path) { navTo(step.path); return; }
    if (!step.target) { setReady(true); return; }
    let tries = 0;
    const id = window.setInterval(() => {
      const el = resolve(step.target);
      tries++;
      if (el || tries > 50) {
        window.clearInterval(id);
        elRef.current = el;
        if (el) {
          const r = el.getBoundingClientRect();
          el.scrollIntoView({ behavior: "smooth", block: r.height > window.innerHeight * 0.6 ? "start" : "center" });
        }
        window.setTimeout(() => setReady(true), el ? 350 : 0);
      }
    }, 100);
    return () => window.clearInterval(id);
  }, [active, i, loc.pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  // Follow the element while the page scrolls or charts finish loading.
  useEffect(() => {
    if (!active || !ready) return;
    let raf = 0;
    const tick = () => {
      const el = elRef.current;
      if (el && el.isConnected) {
        const r = el.getBoundingClientRect();
        const top = Math.max(r.top, 4), bottom = Math.min(r.bottom, window.innerHeight - 4);
        const next = { top: top - PAD, left: r.left - PAD, width: r.width + PAD * 2, height: Math.max(bottom - top, 24) + PAD * 2 };
        setBox((b) => (b && Math.abs(b.top - next.top) < 1 && Math.abs(b.left - next.left) < 1 && Math.abs(b.width - next.width) < 1 && Math.abs(b.height - next.height) < 1 ? b : next));
      }
      raf = requestAnimationFrame(tick);
    };
    tick();
    return () => cancelAnimationFrame(raf);
  }, [active, ready]);

  useLayoutEffect(() => {
    if (tipRef.current) setTipH(tipRef.current.offsetHeight);
  });

  const next = useCallback(() => (i >= STEPS.length - 1 ? end() : setI(i + 1)), [i, end]);
  const back = useCallback(() => setI(Math.max(0, i - 1)), [i]);

  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") end();
      else if (e.key === "ArrowRight" || e.key === "Enter") { e.preventDefault(); next(); }
      else if (e.key === "ArrowLeft") back();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, next, back, end]);

  if (!active) return null;

  // Place the message next to the highlighted element, wherever there is room.
  const vw = window.innerWidth, vh = window.innerHeight, gap = 14;
  const w = Math.min(TIP_W, vw - 24);
  let pos: { top: number; left: number }, side = "center";
  const centered = !step.target || (ready && !box);
  if (centered || !box) {
    pos = { top: Math.max(12, (vh - tipH) / 2), left: (vw - w) / 2 };
  } else {
    const clampL = (x: number) => Math.min(Math.max(12, x), vw - w - 12);
    const clampT = (y: number) => Math.min(Math.max(12, y), vh - tipH - 12);
    if (box.top + box.height + gap + tipH < vh) { side = "below"; pos = { top: box.top + box.height + gap, left: clampL(box.left + box.width / 2 - w / 2) }; }
    else if (box.top - gap - tipH > 0) { side = "above"; pos = { top: box.top - gap - tipH, left: clampL(box.left + box.width / 2 - w / 2) }; }
    else if (box.left + box.width + gap + w < vw) { side = "right"; pos = { top: clampT(box.top + 20), left: box.left + box.width + gap }; }
    else if (box.left - gap - w > 0) { side = "left"; pos = { top: clampT(box.top + 20), left: box.left - gap - w }; }
    else { side = "inside"; pos = { top: vh - tipH - 16, left: (vw - w) / 2 }; }
  }
  const pct = ((i + 1) / STEPS.length) * 100;

  return (
    <div className="tour" role="dialog" aria-modal="true" aria-label="Guided tour">
      <div className="tour-block" />
      {box && !centered
        ? <div className="tour-spot" style={{ top: box.top, left: box.left, width: box.width, height: box.height }} />
        : <div className="tour-dim" />}
      <div key={`${i}-${ready}`} ref={tipRef} className={`tour-tip side-${side}`} style={{ top: pos.top, left: pos.left, width: w, visibility: step.target && !ready ? "hidden" : "visible" }}>
        <div className="tour-progress"><span style={{ width: `${pct}%` }} /></div>
        <div className="tour-head">
          <span className="tour-emoji" aria-hidden>{step.emoji}</span>
          <div>
            <div className="tour-count">Step {i + 1} of {STEPS.length}</div>
            <h3 className="tour-title">{step.title}</h3>
          </div>
        </div>
        <p className="tour-body">{step.body}</p>
        <div className="tour-actions">
          <button className="btn small tour-skip" onClick={end}>{i === STEPS.length - 1 ? "Close" : "Skip tour"}</button>
          <span style={{ flex: 1 }} />
          {i > 0 && <button className="btn small" onClick={back}>← Back</button>}
          <button className="btn small primary" onClick={next} autoFocus>{i === STEPS.length - 1 ? "Finish 🎉" : i === 0 ? "Start the tour →" : "Next →"}</button>
        </div>
      </div>
    </div>
  );
}
