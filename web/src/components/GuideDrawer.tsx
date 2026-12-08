import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { PageGuide } from "../pages/Tutorial";
import { tutorialFor } from "../tutorial/content";
import { Icon } from "./ui";
import { startTour } from "./Tour";

/** Side panel with the tutorial for the page currently open (opened from the top bar). */
export function GuideDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const loc = useLocation();
  const page = tutorialFor(loc.pathname);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  if (!open) return null;
  return (
    <>
      <div className="overlay" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-label="Guide for this page">
        <div className="drawer-head">
          <div>
            <div className="caption">Guide for this page</div>
            <h2 style={{ margin: 0 }}>{page ? page.title : "Tutorial"}</h2>
          </div>
          <button className="btn icon" onClick={onClose} title="Close (Esc)"><Icon name="x" size={16} /></button>
        </div>
        <div className="drawer-body">
          {page ? <PageGuide page={page} compact /> : <p>This page has no specific guide.</p>}
          <p style={{ marginTop: 16 }}><Link to="/tutorial" onClick={onClose}>Open the full tutorial (all pages, glossary, FAQ) →</Link></p>
        </div>
      </aside>
    </>
  );
}

/** One-time welcome card for first-time visitors (remembered per browser). */
export function WelcomeCard() {
  const [show, setShow] = useState(() => {
    try { return localStorage.getItem("vb-welcome-dismissed") !== "1"; } catch { return true; }
  });
  const loc = useLocation();
  if (!show || loc.pathname === "/tutorial") return null;
  const dismiss = () => {
    setShow(false);
    try { localStorage.setItem("vb-welcome-dismissed", "1"); } catch { /* private mode */ }
  };
  return (
    <div className="banner info welcome">
      <Icon name="book" />
      <span style={{ flex: 1 }}>
        <b>New here?</b> Watch the 2-minute animated tour, or read the <Link to="/tutorial">Tutorial</Link> — it explains every page and element of this website.
        On any page, <b>Guide for this page</b> (top bar) explains what you are looking at.
      </span>
      <button className="btn small primary" onClick={() => { dismiss(); startTour(); }}>Take the tour</button>
      <Link className="btn small" to="/tutorial" onClick={dismiss}>Tutorial</Link>
      <button className="btn small" onClick={dismiss}>Dismiss</button>
    </div>
  );
}
