import { useEffect, useRef, useState } from "react";
import type { ProgressEvent } from "../api/types";

/**
 * Live progress for a background job via Server-Sent Events (FR-WEB-10).
 * Falls back to polling /api/jobs/{id}?since=n every 1 s if the EventSource fails.
 */
export function useJobEvents(jobId: string | null | undefined) {
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [finished, setFinished] = useState(false);
  const [mode, setMode] = useState<"sse" | "polling" | "idle">("idle");
  const countRef = useRef(0);

  useEffect(() => {
    setEvents([]);
    setFinished(false);
    countRef.current = 0;
    if (!jobId) {
      setMode("idle");
      return;
    }
    let stopped = false;
    let timer: number | undefined;
    const push = (e: ProgressEvent) => {
      countRef.current += 1;
      setEvents((prev) => [...prev, e]);
      if (e.type === "batch_done") setFinished(true);
    };
    const poll = async () => {
      if (stopped) return;
      try {
        const r = await fetch(`/api/jobs/${encodeURIComponent(jobId)}?since=${countRef.current}`);
        if (r.ok) {
          const j = await r.json();
          (j.events as ProgressEvent[]).forEach(push);
          if (j.status !== "running") {
            setFinished(true);
            return;
          }
        }
      } catch {
        /* retry */
      }
      timer = window.setTimeout(poll, 1000);
    };
    const es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`);
    setMode("sse");
    es.onmessage = (m) => {
      try {
        const e = JSON.parse(m.data) as ProgressEvent;
        if (e.type === "unknown_job") return;
        push(e);
        if (e.type === "batch_done") es.close();
      } catch {
        /* ignore */
      }
    };
    es.onerror = () => {
      es.close();
      if (!stopped && !finished) {
        setMode("polling");
        poll();
      }
    };
    return () => {
      stopped = true;
      es.close();
      if (timer) window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  return { events, finished, mode };
}
