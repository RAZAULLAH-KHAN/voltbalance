import { useMemo, useRef, useState, type ReactNode } from "react";
import { toPng } from "html-to-image";
import { SCHED_COLOR, SCHED_LABEL } from "../theme/colors";
import { download, toCSV } from "../theme/format";

/* ------------------------------------------------------------------ icons (inline SVG, no icon font) */
const PATHS: Record<string, string> = {
  home: "M3 11 12 3l9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z",
  layers: "m12 2 10 6-10 6L2 8zm-10 11 10 6 10-6M2 17l10 6 10-6",
  play: "M7 4v16l13-8z",
  bars: "M4 20V10m6 10V4m6 16v-7m6 7V8",
  cpu: "M9 3v3m6-3v3M9 18v3m6-3v3M3 9h3m-3 6h3m12-6h3m-3 6h3M7 6h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zm3 4h4v4h-4z",
  flask: "M9 3h6M10 3v6L4 19a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2l-6-10V3",
  clock: "M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
  book: "M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zm0 0v16",
  bolt: "M13 2 4 14h7l-1 8 9-12h-7z",
  download: "M12 4v11m0 0 4-4m-4 4-4-4M5 19h14",
  image: "M4 5h16v14H4zm0 11 5-5 4 4 2-2 5 5M15 9h.01",
  expand: "M4 9V4h5M20 9V4h-5M4 15v5h5m11-5v5h-5",
  moon: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z",
  sun: "M12 4V2m0 20v-2m8-8h2M2 12h2m13.7-5.7 1.4-1.4M4.9 19.1l1.4-1.4m0-11.4L4.9 4.9m14.2 14.2-1.4-1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
  info: "M12 16v-4m0-4h.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
  check: "m5 13 4 4L19 7",
  x: "M6 6l12 12M18 6 6 18",
  trash: "M4 7h16M10 11v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3",
};
export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={PATHS[name] ?? PATHS.info} />
    </svg>
  );
}

/* ------------------------------------------------------------------ badges */
export function SchedulerBadge({ name }: { name: string }) {
  return (
    <span className="sched">
      <span className="dot" style={{ background: SCHED_COLOR[name] ?? "#999" }} />
      {SCHED_LABEL[name] ?? name}
    </span>
  );
}

export function StatusPill({ status }: { status: string | null | undefined }) {
  const s = (status ?? "n/a").toLowerCase();
  return <span className={`pill ${s === "n/a" ? "na" : s}`}>{s}</span>;
}

export function VerifyBadge({ status, timingSensitive = 0 }: { status: string | null | undefined; timingSensitive?: number }) {
  const s = (status ?? "n/a").toLowerCase();
  if (s === "pass")
    return (
      <span className="pill pass" title="Every run's metrics hash equals the serial reference">
        <Icon name="check" size={13} /> PASS{timingSensitive ? ` · ${timingSensitive} timing-sensitive` : ""}
      </span>
    );
  if (s === "fail") return <span className="pill fail"><Icon name="x" size={13} /> FAIL</span>;
  return <span className="pill na">verify n/a</span>;
}

export function AssumptionNote({ text = "Assumption — configurable in config/default.yaml" }: { text?: string }) {
  return <span className="tag" title={text}>assumption</span>;
}

/* ------------------------------------------------------------------ metric card */
export function MetricCard(props: {
  label: string;
  value: ReactNode;
  unit?: string;
  delta?: number | null;
  deltaLabel?: string;
  lowerIsBetter?: boolean;
  formula?: string;
}) {
  const { label, value, unit, delta, deltaLabel, lowerIsBetter = true, formula } = props;
  let cls = "neutral";
  if (delta !== null && delta !== undefined && Math.abs(delta) > 0.05) cls = (delta < 0) === lowerIsBetter ? "good" : "bad";
  return (
    <div className="metric" title={formula}>
      <div className="label">{label}{formula && <Icon name="info" size={12} />}</div>
      <div className="value">{value}{unit && <small>{unit}</small>}</div>
      {delta !== null && delta !== undefined && (
        <div className={`delta ${cls}`}>{delta > 0 ? "▲" : delta < 0 ? "▼" : "•"} {Math.abs(delta).toFixed(1)}% {deltaLabel}</div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ chart card (PNG / CSV export, fullscreen) */
export function ChartCard(props: {
  title: string;
  caption: string;
  children: ReactNode;
  csv?: () => Record<string, unknown>[];
  name?: string;
  actions?: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [full, setFull] = useState(false);
  const fname = (props.name ?? props.title).toLowerCase().replace(/[^a-z0-9]+/g, "-");
  const png = async () => {
    if (!ref.current) return;
    const bg = getComputedStyle(document.body).backgroundColor;
    const url = await toPng(ref.current, { pixelRatio: 2, backgroundColor: bg });
    const a = document.createElement("a");
    a.href = url;
    a.download = `${fname}.png`;
    a.click();
  };
  return (
    <>
      {full && <div className="overlay" onClick={() => setFull(false)} />}
      <div className={`card ${full ? "fullscreen" : ""}`} ref={ref}>
        <div className="card-head">
          <div>
            <h3>{props.title}</h3>
            <p className="caption">{props.caption}</p>
          </div>
          <div className="toolbar">
            {props.actions}
            <button className="btn icon" title="Download PNG" onClick={png}><Icon name="image" size={15} /></button>
            {props.csv && (
              <button className="btn icon" title="Download CSV" onClick={() => download(`${fname}.csv`, toCSV(props.csv!()))}>
                <Icon name="download" size={15} />
              </button>
            )}
            <button className="btn icon" title={full ? "Close" : "Fullscreen"} onClick={() => setFull(!full)}>
              <Icon name={full ? "x" : "expand"} size={15} />
            </button>
          </div>
        </div>
        {props.children}
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ empty / loading */
export function EmptyState({ icon = "bars", text, action }: { icon?: string; text: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <Icon name={icon} size={40} />
      <p>{text}</p>
      {action}
    </div>
  );
}

export function Skeleton({ h = 260 }: { h?: number }) {
  return <div className="skeleton" style={{ height: h }} />;
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return <div className="banner error">{(error as Error).message ?? String(error)}</div>;
}

/* ------------------------------------------------------------------ sortable data table with CSV export */
export interface Col<T> {
  key: string;
  label: string;
  num?: boolean;
  render?: (row: T) => ReactNode;
  value?: (row: T) => number | string;
  best?: "min" | "max";
  title?: string;
}

export function DataTable<T extends Record<string, any>>(props: {
  rows: T[];
  cols: Col<T>[];
  csvName?: string;
  maxHeight?: number;
  rowKey?: (r: T, i: number) => string;
}) {
  const { rows, cols, csvName } = props;
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const val = (c: Col<T>, r: T) => (c.value ? c.value(r) : r[c.key]);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const c = cols.find((x) => x.key === sort.key)!;
    return [...rows].sort((a, b) => {
      const va = val(c, a), vb = val(c, b);
      return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, sort, cols]);
  const bests = useMemo(() => {
    const out: Record<string, number> = {};
    cols.forEach((c) => {
      if (!c.best) return;
      const vs = rows.map((r) => Number(val(c, r))).filter((v) => !Number.isNaN(v));
      if (vs.length) out[c.key] = c.best === "min" ? Math.min(...vs) : Math.max(...vs);
    });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, cols]);
  return (
    <div>
      {csvName && (
        <div className="row" style={{ justifyContent: "flex-end", marginBottom: 6 }}>
          <button className="btn small" onClick={() => download(`${csvName}.csv`, toCSV(rows as Record<string, unknown>[]))}>
            <Icon name="download" size={13} /> CSV
          </button>
        </div>
      )}
      <div className="table-wrap" style={{ maxHeight: props.maxHeight }}>
        <table>
          <thead>
            <tr>
              {cols.map((c) => (
                <th key={c.key} className={`sortable ${c.num ? "num" : ""}`} title={c.title}
                  onClick={() => setSort({ key: c.key, dir: sort?.key === c.key ? (-sort.dir as 1 | -1) : 1 })}>
                  {c.label}{sort?.key === c.key ? (sort.dir === 1 ? " ▲" : " ▼") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.map((r, i) => (
              <tr key={props.rowKey ? props.rowKey(r, i) : i}>
                {cols.map((c) => {
                  const isBest = c.best && bests[c.key] !== undefined && Math.abs(Number(val(c, r)) - bests[c.key]) < 1e-9;
                  return (
                    <td key={c.key} className={`${c.num ? "num" : ""} ${isBest ? "best" : ""}`}>
                      {c.render ? c.render(r) : String(r[c.key] ?? "—")}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function Seg<T extends string | number>(props: { value: T; options: { v: T; label: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <div className="seg">
      {props.options.map((o) => (
        <button key={String(o.v)} className={o.v === props.value ? "on" : ""} onClick={() => props.onChange(o.v)} type="button">
          {o.label}
        </button>
      ))}
    </div>
  );
}
