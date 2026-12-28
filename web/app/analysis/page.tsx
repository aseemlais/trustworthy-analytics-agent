"use client";
import { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  ChartNoAxesCombined,
  Download,
  GitBranch,
  Map,
  Printer,
  Search,
} from "lucide-react";
import "./workspace.css";

const modes = {
  investigate: {
    label: "Investigate",
    icon: Search,
    help: "Find the region with the largest net revenue decline. Check orders, returns, stores and categories.",
    examples: ["Where did sales fall most, and what changed?"],
  },
  regional: {
    label: "Compare regions",
    icon: Map,
    help: "Compare net revenue, gross sales or gross margin. Rank by November total or monetary change and explore up to three stores.",
    examples: [
      "Which region led in net revenue and what was its top store?",
      "Compare gross margin across regions.",
      "Where did gross sales increase the most and which three stores gained the most there?",
      "Which region had the largest sales decline and which three stores contributed most to that decline?",
    ],
  },
  counts: {
    label: "Combine counts",
    icon: GitBranch,
    help: "Count up to four tables across the entire dataset. Ask for separate queries to run independent reads in parallel.",
    examples: [
      "Count stores and regions and subtract the second count from the first.",
      "Count stores and regions using separate queries.",
      "Count stores and regions sequentially.",
    ],
  },
};
type Mode = keyof typeof modes;
type Row = Record<string, number | string>;
type Result = {
  mode: Mode;
  plan: { metric?: string };
  summary: string;
  tokens: number;
  model: string | null;
  elapsed_ms: number;
  trace: {
    steps: string[];
    reads: number;
    peak_in_flight?: number;
    execution_ms: number;
  };
  data: Record<string, unknown>;
};
const label = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (x) => x.toUpperCase());
const fmt = (x: unknown, d = 2) =>
  Number(x).toLocaleString("en-US", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });
function Grid({ rows }: { rows: Row[] }) {
  if (!rows.length) return null;
  const keys = Object.keys(rows[0]);
  return (
    <div className="grid27">
      <table>
        <thead>
          <tr>
            {keys.map((k) => (
              <th key={k}>{label(k)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {keys.map((k) => (
                <td key={k}>{r[k]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Bars({
  title,
  values,
}: {
  title: string;
  values: Record<string, number>;
}) {
  const max = Math.max(...Object.values(values).map(Number).map(Math.abs), 1);
  return (
    <div>
      <h3>{title}</h3>
      {Object.entries(values)
        .sort((a, b) => Number(a[1]) - Number(b[1]))
        .map(([k, v]) => (
          <div className="bar27" key={k}>
            <span>{label(k)}</span>
            <div>
              <i
                style={{
                  width: (Math.abs(Number(v)) * 100) / max + "%",
                  background: Number(v) < 0 ? "#cc533a" : "#058366",
                }}
              />
            </div>
            <b>
              {Number(v) > 0 ? "+" : ""}
              {fmt(v)}
            </b>
          </div>
        ))}
    </div>
  );
}
function Investigation({ d }: { d: Result["data"] }) {
  const totals = d.monthly_totals as Record<string, Row>,
    a = totals["2026-10"],
    b = totals["2026-11"];
  const metrics = {
    net: "Net revenue",
    orders: "Orders",
    gross: "Gross sales",
    returns: "Returned value",
    aov: "Average order value",
  };
  const rows = Object.entries(metrics).map(([k, measure]) => {
    const digits = k === "orders" ? 0 : 2;
    return {
      measure,
      october: fmt(a[k], digits),
      november: fmt(b[k], digits),
      change: fmt(Number(b[k]) - Number(a[k]), digits),
    };
  });
  return (
    <>
      <Grid rows={rows} />
      <h3>Largest store declines</h3>
      <Grid
        rows={Object.entries(
          d.largest_store_declines as Record<string, Record<string, Row>>,
        )
          .sort(
            ([, x], [, y]) =>
              Number(x["2026-11"].net) -
              Number(x["2026-10"].net) -
              Number(y["2026-11"].net) +
              Number(y["2026-10"].net),
          )
          .map(([store, v]) => ({
            store,
            oct_orders: v["2026-10"].orders,
            nov_orders: v["2026-11"].orders,
            oct_net: fmt(v["2026-10"].net),
            nov_net: fmt(v["2026-11"].net),
          }))}
      />
      <Bars
        title="Revenue change by category"
        values={d.category_changes as Record<string, number>}
      />
      <Bars
        title="Revenue change by store"
        values={Object.fromEntries(
          Object.entries(d.store_changes as Record<string, number>).map(
            ([k, v]) => ["Store " + k, v],
          ),
        )}
      />
      <h3>How the totals reconcile</h3>
      <p>
        Order volume at October’s average value contributed{" "}
        {fmt(d.order_volume_component)}. The change in average order value
        contributed {fmt(d.aov_component)}. Together they explain{" "}
        {fmt(d.net_change)} in net revenue change.
      </p>
      <p>
        Each chart breaks down the same change. Check daily order capture,
        cancellations and opening days before drawing conclusions about causes.
      </p>
    </>
  );
}
function downloadReport(result: Result, question: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify({ question, result }, null, 2)], {
      type: "application/json",
    }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "retail-" + result.mode + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function Report({ result: r, question }: { result: Result; question: string }) {
  const d = r.data;
  const ranked = (rows: Row[]) =>
    rows.map((x) => ({
      group: x.region ?? "Store " + x.store_id,
      october: fmt(x.october),
      november: fmt(x.november),
      change: fmt(x.change),
    }));
  return (
    <article id="report27">
      <div className="line27">
        <strong>
          {r.mode === "counts"
            ? "Full dataset"
            : (r.plan.metric ?? "Net revenue") + " · INR · Nov vs Oct 2026"}
        </strong>
        <button onClick={() => downloadReport(r, question)}>
          <Download size={17} />
          Report data
        </button>
        <button onClick={() => window.print()}>
          <Printer size={17} />
          Print / Save PDF
        </button>
      </div>
      <h2>{question}</h2>
      <p>{r.summary}</p>
      {r.mode === "investigate" ? (
        <Investigation d={d} />
      ) : r.mode === "counts" ? (
        <Grid
          rows={Object.entries(d).map(([k, v]) => ({
            measure: label(k),
            value: fmt(v, 0),
          }))}
        />
      ) : (
        <>
          <Grid rows={ranked(d.regions as Row[])} />
          {Boolean(d.store_region) && (
            <>
              <h3>Stores in {String(d.store_region)}</h3>
              <Grid rows={ranked(d.stores as Row[])} />
            </>
          )}
        </>
      )}
      <h3>Execution path</h3>
      <div className="steps27">
        {r.trace.steps.map((s, i) => (
          <span key={s}>
            {i + 1} · {s === "dag" ? "Parallel DAG" : label(s)}
          </span>
        ))}
      </div>
      <p>
        {r.model ?? "Built-in plan"} · {r.tokens} tokens · {r.trace.reads} SQL
        reads{" "}
        {r.trace.peak_in_flight
          ? " · Peak concurrent reads " + r.trace.peak_in_flight
          : ""}{" "}
        · {r.elapsed_ms} ms total
      </p>
      <details>
        <summary>View plan</summary>
        <pre>{JSON.stringify(r.plan, null, 2)}</pre>
      </details>
      <small>
        Private MCP tools · Read-only PostgreSQL · Synthetic retail data
      </small>
    </article>
  );
}
export default function Analysis() {
  const [mode, setMode] = useState<Mode>("investigate"),
    [question, setQuestion] = useState(modes.investigate.examples[0]),
    [result, setResult] = useState<Result | null>(null),
    [busy, setBusy] = useState(""),
    [error, setError] = useState("");
  function select(m: Mode, q: string) {
    setMode(m);
    setQuestion(q);
    setResult(null);
    setError("");
  }
  async function run() {
    setBusy("Connecting to the reader…");
    setResult(null);
    setError("");
    try {
      for (let i = 0; i < 4; i++) {
        const ready = await fetch("/api/ask", { cache: "no-store" })
          .then((r) => r.ok)
          .catch(() => false);
        if (ready) break;
        if (i === 3) throw Error();
        setBusy("The free server is waking up…");
        await new Promise((resolve) => setTimeout(resolve, 3000));
      }
      setBusy("Running guarded queries…");
      const res = await fetch(
        "/api/analysis",
        mode === "investigate"
          ? { cache: "no-store" }
          : {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                mode,
                question: question.trim(),
              }),
            },
      );
      if (!res.ok) {
        setError(
          res.status === 429
            ? "Busy or rate limited. Try again in a minute."
            : res.status === 422
              ? "This question doesn’t fit the selected analysis. Try an example."
              : "Could not verify the results. Try a built-in example or retry shortly.",
        );
        return;
      }
      setResult(await res.json());
    } catch {
      setError("The service did not respond. Try again shortly.");
    } finally {
      setBusy("");
    }
  }
  return (
    <div className="ws27">
      <div className="line27">
        <Link href="/">
          <ArrowLeft size={17} />
          Ask AI
        </Link>
        <a href="/south-review.pdf" download>
          <Download size={17} />
          South case study
        </a>
      </div>
      <h1>
        <ChartNoAxesCombined />
        Analysis workspace
      </h1>
      <p>
        Synthetic retail ·{" "}
        {mode === "counts"
          ? "January 2025 through November 2026"
          : "November vs October 2026 · INR"}
      </p>
      <section>
        <div className="tabs27">
          {(Object.keys(modes) as Mode[]).map((m) => {
            const Icon = modes[m].icon;
            return (
              <button
                key={m}
                disabled={!!busy}
                aria-pressed={mode === m}
                onClick={() => select(m, modes[m].examples[0])}
              >
                <Icon size={17} />
                {modes[m].label}
              </button>
            );
          })}
        </div>
        <p>{modes[mode].help}</p>
        {mode === "investigate" ? (
          <h2>{question}</h2>
        ) : (
          <>
            <select
              aria-label="Examples"
              disabled={!!busy}
              value={modes[mode].examples.includes(question) ? question : ""}
              onChange={(e) => select(mode, e.target.value)}
            >
              <option value="">Custom question</option>
              {modes[mode].examples.map((q, i) => (
                <option key={q} value={q}>
                  {
                    (mode === "counts"
                      ? [
                          "Combined counts",
                          "Parallel reads",
                          "Sequential reads",
                        ]
                      : [
                          "Leading region and store",
                          "Gross margin comparison",
                          "Gross sales increases",
                          "Net revenue declines",
                        ])[i]
                  }
                </option>
              ))}
            </select>
            <textarea
              aria-label="Analysis question"
              disabled={!!busy}
              value={question}
              maxLength={500}
              onChange={(e) => select(mode, e.target.value)}
              placeholder="Ask about synthetic retail data"
            />
            <small>
              Custom questions go to Groq. Use synthetic data only. Review the
              interpreted plan before using results.
            </small>
          </>
        )}
        <button
          className="run27"
          onClick={run}
          disabled={!!busy || !question.trim()}
        >
          {busy || "Run analysis"}
          <ArrowRight size={18} />
        </button>
        {error && <p role="alert">{error}</p>}
      </section>
      <div aria-live="polite">
        {result && <Report question={question} result={result} />}
      </div>
    </div>
  );
}
