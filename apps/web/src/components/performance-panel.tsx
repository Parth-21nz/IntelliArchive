import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import styles from "./performance.module.css";

type Sample = {
  operation: string;
  provider: string | null;
  failed: boolean;
  at: number;
  parts: Record<string, number>;
};
type Report = {
  samples: Sample[];
  queued: number;
  processing: number;
  providers: { provider: string; replies: number; average_ms: number; slowest_ms: number }[];
};

function duration(ms: number) {
  if (ms >= 60000) return (ms / 60000).toFixed(1) + " min";
  if (ms >= 1000) return (ms / 1000).toFixed(2) + " s";
  return ms > 0 && ms < 1 ? "<1 ms" : Math.round(ms) + " ms";
}

function total(row: Sample) {
  return Object.values(row.parts).reduce((sum, value) => sum + value, 0);
}

export function PerformancePanel() {
  const [report, setReport] = useState<Report>();
  const [operation, setOperation] = useState("Chat");
  const [selection, setSelection] = useState("average");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!loading) return;
    let active = true;
    api<Report>("/performance")
      .then(data => {
        if (active) {
          setReport(data);
          setSelection("average");
          setError(false);
        }
      })
      .catch(() => { if (active) setError(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [loading]);

  const rows = report?.samples.filter(row => row.operation === operation) ?? [];
  const completed = rows.filter(row => !row.failed);
  const times = completed.map(total).sort((a,b) => a-b);
  const n = times.length;
  const median = (times[Math.floor(n/2)] + times[Math.floor((n-1)/2)]) / 2;
  const selected = selection === "average" ? completed : [rows[Number(selection)]];
  const parts = new Map<string, number>();
  for (const row of selected) {
    for (const [label, ms] of Object.entries(row.parts)) {
      parts.set(label, (parts.get(label) ?? 0) + ms / selected.length);
    }
  }
  const stages = [...parts].sort((a,b) => b[1] - a[1]);
  const sum = stages.reduce((acc, [,ms]) => acc + ms, 0);

  return <section className={styles.panel} aria-busy={loading}>
    <div className={styles.toolbar}>
      <span>{report ? `${report.queued} queued · ${report.processing} processing` : loading ? "Loading timings…" : "Unavailable"}</span>
      <button type="button" disabled={loading} onClick={() => setLoading(true)}>
        <RefreshCw size={15} /> Refresh
      </button>
    </div>
    {error && <p role="alert">Couldn’t load fresh timings. Try refreshing.</p>}
    <div className={styles.tabs}>
      {["Chat", "Upload", "Indexing", "Workspace"].map(name =>
        <button key={name} aria-pressed={operation === name} onClick={() => {
          setOperation(name);
          setSelection("average");
        }}>{name}</button>)}
    </div>
    {report && !rows.length && <p className={styles.empty}>
      No {operation.toLowerCase()} timings yet. {({
        Chat: "Ask a question",
        Upload: "Upload a document",
        Indexing: "Wait for a new document to finish processing",
        Workspace: "Reload the workspace"
      } as Record<string,string>)[operation]}, then reopen this panel.
    </p>}
    {!!rows.length && <>
      <div className={styles.stats}>
        <div>Median<strong>{n ? duration(median) : "—"}</strong></div>
        <div>95th percentile<strong>{n >= 20 ? duration(times[Math.ceil(n*.95)-1]) : "—"}</strong></div>
        <div>Completed<strong>{n}</strong></div>
        <div>Failed<strong>{rows.length-n}</strong></div>
      </div>
      <div className={styles.toolbar}>
        <select aria-label="Timing breakdown" value={selection} onChange={e => setSelection(e.target.value)}>
          <option value="average">Average of completed runs</option>
          {rows.map((row,i) => <option key={i} value={i}>
            {i === 0 ? "Latest · " : ""}{new Date(row.at).toLocaleString()} · {row.provider && row.provider+" · "}{duration(total(row))}{row.failed && " · Failed"}
          </option>)}
        </select>
        <strong>{selected.length ? duration(sum) : "—"}</strong>
      </div>
      {!selected.length && <p>Select a failed run to see its timings.</p>}
      {stages.map(([label, ms], i) => {
        const percent = sum ? ms / sum * 100 : 0;
        return <div className={styles.row} key={label}>
          <span>{label}</span><span>{duration(ms)} · {Math.round(percent)}%</span>
          <div><div style={{width: percent+"%", opacity: i ? .48 : 1}} /></div>
        </div>;
      })}
      <small>Median and 95th percentile use completed runs. {n < 20 && "The 95th percentile appears after 20 completions. "}
        {operation === "Indexing" && "Queue wait is measured on first attempts only. "}
        {operation === "Upload" && "See Indexing for queue wait and text processing. "}
      </small>
    </>}
    <small>Stage timings cover the last 200 operations in this workspace on this machine. They exclude browser rendering and the trip between your browser and the server.</small>
    {operation === "Chat" && report && report.providers.length > 0 && <>
      <table className={styles.history}>
        <caption>All saved replies</caption>
        <thead><tr><th>Provider</th><th>Replies</th><th>Average</th><th>Slowest</th></tr></thead>
        <tbody>{report.providers.map(p => <tr key={p.provider}>
          <td>{p.provider}</td><td>{p.replies}</td>
          <td>{duration(p.average_ms)}</td><td>{duration(p.slowest_ms)}</td>
        </tr>)}</tbody>
      </table>
      <small>Saved times include search and answer preparation, before saving the conversation. They don’t isolate the provider call.</small>
    </>}
  </section>;
}
