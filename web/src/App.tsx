import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { GuideDrawer, WelcomeCard } from "./components/GuideDrawer";
import { Icon } from "./components/ui";
import { STATIC_DEMO } from "./api/client";
import { Tour, startTour } from "./components/Tour";
import { useSystem } from "./hooks/useSystem";
import Overview from "./pages/Overview";
import ScenarioPage from "./pages/Scenario";
import RunSimulator from "./pages/RunSimulator";
import RunDetail from "./pages/RunDetail";
import Compare from "./pages/Compare";
import ParallelLab from "./pages/ParallelLab";
import Ablation from "./pages/Ablation";
import History from "./pages/History";
import About from "./pages/About";
import Tutorial from "./pages/Tutorial";

const NAV = [
  { to: "/tutorial", label: "Tutorial (start here)", icon: "info" },
  { to: "/", label: "Overview", icon: "home", end: true },
  { to: "/scenario", label: "Scenario", icon: "layers" },
  { to: "/run", label: "Run Simulator", icon: "play" },
  { to: "/compare", label: "Compare Schedulers", icon: "bars" },
  { to: "/parallel", label: "Parallel Lab", icon: "cpu" },
  { to: "/ablation", label: "Ablation Study", icon: "flask" },
  { to: "/history", label: "History", icon: "clock" },
  { to: "/about", label: "Methodology & About", icon: "book" },
];

function useTheme() {
  const [theme, setTheme] = useState<string>(() => {
    try { return localStorage.getItem("vb-theme") ?? "light"; } catch { return "light"; }
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("vb-theme", theme); } catch { /* private mode */ }
  }, [theme]);
  return [theme, setTheme] as const;
}

export default function App() {
  const { data: sys } = useSystem();
  const [theme, setTheme] = useTheme();
  const loc = useLocation();
  const [guide, setGuide] = useState(() => new URLSearchParams(window.location.search).get("guide") === "1");
  const title = NAV.find((n) => (n.end ? loc.pathname === n.to : loc.pathname === n.to || loc.pathname.startsWith(n.to + "/")))?.label
    ?? (loc.pathname.startsWith("/runs/") ? "Run Detail" : "VoltBalance");
  const job = sys?.current_job;
  const reviewer = sys?.mode === "reviewer";
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo"><Icon name="bolt" size={20} /></div>
          <div><b>VoltBalance</b><small>Power- &amp; carbon-aware GPU scheduler</small></div>
        </div>
        <nav className="nav">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end}><Icon name={n.icon} /><span>{n.label}</span></NavLink>
          ))}
        </nav>
      </aside>
      <div className="main">
        <header className="topbar">
          <div className="title">{title}</div>
          <div className="right">
            <span className={`pill ${reviewer ? "warn" : "running"}`} title="Set VB_MODE=reviewer for read-only mode">
              {reviewer ? "Reviewer (read-only)" : "Experimenter"}
            </span>
            <span className={`pill ${sys?.busy ? "running" : "na"}`}>
              {sys?.busy && job ? `Running: ${job.kind} ${job.done}/${job.total || "?"}` : "Runner idle"}
            </span>
            {sys && <span className="pill na" title={sys.machine.cpu_model}>{sys.machine.logical_cores} logical / {sys.machine.physical_cores} physical cores</span>}
            {loc.pathname !== "/tutorial" && (
              <button className="btn small primary" data-tour="guide-btn" title="Explain every element of this page" onClick={() => setGuide(true)}>
                <Icon name="book" size={14} /> Guide for this page
              </button>
            )}
            <button className="btn small" data-tour="tour-btn" title="Animated step-by-step tour of the website" onClick={startTour}>
              <Icon name="play" size={14} /> Take the tour
            </button>
            <button className="btn icon" title="Toggle dark mode" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
              <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
            </button>
          </div>
        </header>
        <main className="content">
          <WelcomeCard />
          {reviewer && <div className="banner warn"><Icon name="info" /> {STATIC_DEMO
            ? "Online demo: a read-only copy of our real results. Everything can be viewed and exported; to run new simulations, run the project locally."
            : "Reviewer mode: viewing only. Run, edit and delete controls are hidden; exports still work."}</div>}
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/scenario" element={<ScenarioPage />} />
            <Route path="/run" element={<RunSimulator />} />
            <Route path="/runs/:id" element={<RunDetail />} />
            <Route path="/compare" element={<Compare />} />
            <Route path="/compare/:batchId" element={<Compare />} />
            <Route path="/parallel" element={<ParallelLab />} />
            <Route path="/parallel/:benchmarkId" element={<ParallelLab />} />
            <Route path="/ablation" element={<Ablation />} />
            <Route path="/ablation/:batchId" element={<Ablation />} />
            <Route path="/history" element={<History />} />
            <Route path="/about" element={<About />} />
            <Route path="/tutorial" element={<Tutorial />} />
            <Route path="*" element={<p>Page not found.</p>} />
          </Routes>
        </main>
      </div>
      <GuideDrawer open={guide} onClose={() => setGuide(false)} />
      <Tour />
    </div>
  );
}
