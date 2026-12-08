import { useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "../components/ui";
import { startTour } from "../components/Tour";
import { COMMON_ELEMENTS, GLOSSARY, TUTORIAL, type TutorialElement, type TutorialPage } from "../tutorial/content";

const TOUR_ORDER = ["overview", "scenario", "run", "run-detail", "compare", "parallel", "ablation", "history", "about"];

export function ElementList({ elements, start = 1 }: { elements: TutorialElement[]; start?: number }) {
  return (
    <ol className="tut-elements" start={start}>
      {elements.map((e) => (
        <li key={e.name}>
          <b>{e.name}</b>
          <dl className="tut-kv">
            <dt>What it shows</dt><dd>{e.what}</dd>
            <dt>How to use it</dt><dd>{e.how}</dd>
            <dt>Why it is there</dt><dd>{e.why}</dd>
          </dl>
        </li>
      ))}
    </ol>
  );
}

export function PageGuide({ page, compact = false }: { page: TutorialPage; compact?: boolean }) {
  const openPath = page.path === "/runs/" ? "/compare" : page.path;
  return (
    <div>
      <p className="tut-purpose">{page.purpose}</p>
      {!compact && (
        <p className="caption" style={{ marginBottom: 10 }}>
          <Link to={openPath}>Open the {page.title} page →</Link>
          {page.path === "/runs/" && " (open any run from Compare, History or Run Simulator)"}
        </p>
      )}
      <h4 className="tut-h4">Try this</h4>
      <ol className="tut-try">{page.tryThis.map((t) => <li key={t}>{t}</li>)}</ol>
      <h4 className="tut-h4">Every element on this page</h4>
      <ElementList elements={page.elements} />
    </div>
  );
}

export default function Tutorial() {
  const [open, setOpen] = useState<string | null>("overview");
  const pages = TOUR_ORDER.map((id) => TUTORIAL.find((t) => t.id === id)!).filter(Boolean);
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Tutorial: how to use this website</h1>
          <p>A guided tour of every page and every element: what it shows, how to use it, and why it is there.</p>
        </div>
        <button className="btn primary" onClick={startTour}><Icon name="play" size={15} /> Start the animated tour</button>
      </div>

      <div className="card">
        <h2>Start here</h2>
        <p>
          <b>VoltBalance</b> simulates one day of a shared data centre with <b>192 GPUs</b> (32 H100, 64 A100, 96 L4) that must
          stay under a <b>power limit</b> (45 kW, dropping to 30 kW from 17:00 to 21:00) while electricity gets cleaner or
          dirtier by the hour. Four schedulers decide which GPU type and power level (100 / 80 / 60 %) each piece of work gets:
          <b> FIFO</b>, <b>Reactive</b>, <b>CADF</b> and our own <b>VoltBalance</b>, which solves an optimisation problem every 30 minutes.
        </p>
        <p>
          The <b>parallel-computing</b> part runs the 40 independent experiments (4 schedulers × 2 power conditions × 5 seeds)
          on several CPU worker processes through a shared task queue, measures the speedup and checks that every parallel
          result is identical to the serial one.
        </p>
        <div className="tut-callout">
          <Icon name="info" />
          <span>On every page, click <b>Guide for this page</b> in the top bar to open the explanation of that page in a side panel.</span>
        </div>
      </div>

      <div className="card">
        <h2>A 10-minute tour</h2>
        <p className="caption" style={{ marginBottom: 8 }}>Follow these steps in order; each opens a page in this tab.</p>
        <ol className="tut-try">
          <li><Link to="/">Overview</Link> — read the five headline cards (CO₂ saved, breaches, urgent service, deadlines, speedup).</li>
          <li><Link to="/scenario">Scenario</Link> — switch to Reduced and see the power limit drop at 17:00, when carbon and chat demand peak.</li>
          <li><Link to="/compare">Compare Schedulers</Link> — read the table on the Reduced tab; bold values are the best.</li>
          <li>From the Compare page, tick <i>show per-seed values</i> and click <b>open</b> on a FIFO and a VoltBalance row of seed 1: the <b>Run Detail</b> page shows red breaches for FIFO and none for VoltBalance.</li>
          <li><Link to="/parallel">Parallel Lab</Link> — speedup, efficiency, the worker Gantt and the PASS correctness banner.</li>
          <li><Link to="/ablation">Ablation Study</Link> — which VoltBalance feature saves the most CO₂.</li>
          <li><Link to="/about">Methodology &amp; About</Link> — the reasoning, the formal model and the references.</li>
        </ol>
      </div>

      <div className="card">
        <h2>Page-by-page guide</h2>
        <p className="caption" style={{ marginBottom: 10 }}>Click a page to expand its guide.</p>
        {pages.map((p, i) => (
          <div key={p.id} className="tut-section">
            <button className="tut-toggle" onClick={() => setOpen(open === p.id ? null : p.id)} aria-expanded={open === p.id}>
              <span className="tut-num">{i + 1}</span>
              <span className="tut-title">{p.title}</span>
              <span className="caption tut-sub">{p.purpose}</span>
              <span className="tut-chev">{open === p.id ? "−" : "+"}</span>
            </button>
            {open === p.id && <div className="tut-body"><PageGuide page={p} /></div>}
          </div>
        ))}
      </div>

      <div className="card">
        <h2>Interface elements found on many pages</h2>
        <ElementList elements={COMMON_ELEMENTS} />
      </div>

      <div className="card">
        <h2>Glossary</h2>
        <dl className="kv" style={{ rowGap: 8 }}>
          {GLOSSARY.map(([k, v]) => (
            <div key={k} style={{ display: "contents" }}><dt><b>{k}</b></dt><dd>{v}</dd></div>
          ))}
        </dl>
      </div>

      <div className="card">
        <h2>Frequently asked questions</h2>
        <dl className="tut-faq">
          <dt>Are these real GPUs?</dt>
          <dd>No. The GPUs, power and carbon are simulated with public specifications and stated assumptions (Scenario page). Only the experiment runs use the real CPU cores of the server.</dd>
          <dt>Why can I not see Run or Delete buttons?</dt>
          <dd>The site is in Reviewer (read-only) mode — see the badge in the top bar. Everything can still be viewed and exported.</dd>
          <dt>Why is a button greyed out?</dt>
          <dd>Another batch is running (top bar: "Running …"). Only one job runs at a time so timings are not disturbed.</dd>
          <dt>Which results are the official ones?</dt>
          <dd>Grid <code>b-20261128-171340-20c53e</code>, benchmark <code>bm-20261128-171822-0b72a7</code>, ablation <code>b-20261128-171509-441e88</code>. Pages open these by default.</dd>
          <dt>Why is the speedup 4× with 8 workers, not 8×?</dt>
          <dd>Ten long VoltBalance runs cannot be split evenly over 8 workers (load imbalance), 8 workers exceed the 6 physical cores (oversubscription), and starting the processes is serial (Amdahl's law). Parallel Lab explains each.</dd>
          <dt>How do I know parallel results are correct?</dt>
          <dd>Every run's results are fingerprinted; the green PASS badge means all 40 fingerprints match the serial run in every trial.</dd>
        </dl>
      </div>
    </div>
  );
}
