// Formatting helpers (units, mean ± std, clock labels).
export function slotClock(slot: number): string {
  const m = slot * 30;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

export function num(v: number | null | undefined, nd = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("en-US", { minimumFractionDigits: nd, maximumFractionDigits: nd });
}

export function pm(mean: number | null | undefined, std: number | null | undefined, nd = 2): string {
  if (mean === null || mean === undefined) return "—";
  return `${num(mean, nd)} ± ${num(std ?? 0, nd)}`;
}

export function pct(v: number | null | undefined, nd = 1): string {
  return v === null || v === undefined ? "—" : `${num(v, nd)}%`;
}

export function secs(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  if (v < 60) return `${num(v, v < 10 ? 2 : 1)} s`;
  return `${Math.floor(v / 60)} min ${Math.round(v % 60)} s`;
}

export function shortId(id: string | null | undefined): string {
  if (!id) return "—";
  return id.length > 16 ? id.slice(0, 18) + "…" : id;
}

export function dateTime(s: string | null | undefined): string {
  if (!s) return "—";
  return s.replace("T", " ").slice(0, 16);
}

export function deltaPct(value: number, base: number): number {
  return base ? (100 * (value - base)) / base : 0;
}

/** CSV text from rows of objects (header = union of keys). */
export function toCSV(rows: Record<string, unknown>[]): string {
  if (!rows.length) return "";
  const keys = Array.from(rows.reduce((s, r) => { Object.keys(r).forEach((k) => s.add(k)); return s; }, new Set<string>()));
  const esc = (v: unknown) => {
    const t = v === null || v === undefined ? "" : String(v);
    return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
  };
  return [keys.join(","), ...rows.map((r) => keys.map((k) => esc(r[k])).join(","))].join("\n");
}

export function download(name: string, content: string | Blob, type = "text/csv") {
  const blob = content instanceof Blob ? content : new Blob(["﻿" + content], { type });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
