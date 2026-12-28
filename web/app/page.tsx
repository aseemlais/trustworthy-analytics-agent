"use client";
import Feedback from "./feedback";
import { remember, type Step } from "./router/history";
import Link from "next/link";

import { useRef, useState } from "react";
import {
  Activity,
  Sparkles,
  History,
  Bookmark,
  Database,
  ChevronDown,
  CircleHelp,
  ArrowRight,
  ChartColumn,
  Table2,
  Code2,
  Download,
  X,
  Clock3,
  Trash2,
  TrendingUp,
  ShoppingBag,
  Search,
  Check,
  Copy,
  ShieldCheck,
  LoaderCircle,
} from "lucide-react";
import { Report, type Result as AnalysisResult } from "./report";
import examples from "./examples.json";

type Cell = string | number | null | boolean;
type Result = {
  report?: AnalysisResult;
  routing?: Step[];
  run_id?: string;
  stored?: boolean;
  question: string;
  status: string;
  answer: string;
  sql: string | null;
  columns: string[];
  rows: Record<string, Cell>[];
  chart_spec: { x: string; y: string } | null;
  model: string | null;
  tokens: number;
  latency_ms?: number;
  sample?: boolean;
  assumptions: string[];
};
const initial: Result = { ...examples[0], sample: true };
const colors = ["#3478ef", "#14b482", "#ffb923", "#f2595d"];
const labels = [
  "Sales by region",
  "Compare regions",
  "Retail counts",
  "Investigate a decline",
];
const icons = [TrendingUp, ChartColumn, ShoppingBag, Search];
const title = (key: string) =>
  key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const amount = (n: number) =>
  new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(n);
const money = (key: string) =>
  /sales|revenue|margin|order_value|price|cost/.test(key);
function display(key: string, value: Cell) {
  if (value === null) return "—";
  if (
    typeof value === "number" ||
    (typeof value === "string" && /^-?\d+\.\d+$/.test(value))
  )
    return (money(key) ? "₹" : "") + amount(Number(value));
  return String(value);
}
function download(r: Result) {
  const csv = [r.columns, ...r.rows.map((row) => r.columns.map((k) => row[k]))]
    .map((row) =>
      row
        .map((v) => {
          const s = String(v ?? "");
          return (
            '"' +
            (/^[\s]*[=+@-]/.test(s) && !Number.isFinite(Number(s)) ? "'" : "") +
            s.replaceAll('"', '""') +
            '"'
          );
        })
        .join(","),
    )
    .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = "retail-results.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function Chart({ r }: { r: Result }) {
  const { x, y } = r.chart_spec!;
  const max = Math.max(1, ...r.rows.map((row) => Math.abs(Number(row[y]))));
  const scale = max >= 1000000 ? 1000000 : max >= 1000 ? 1000 : 1;
  const step = Math.ceil((max / scale / 4) * 10) / 10;
  const unit = scale === 1 ? "" : scale === 1000 ? "K" : "M";
  const negative = r.rows.some((row) => Number(row[y]) < 0);
  const ticks = negative ? [4, 2, 0, -2, -4] : [4, 3, 2, 1, 0];
  const prefix = money(y) ? "₹" : "";
  return (
    <div className="plot">
      <div className="axis">
        {ticks.map((i) => (
          <span key={i}>
            {prefix}
            {amount(i * step)}
            {unit}
          </span>
        ))}
      </div>
      <div className="scroll">
        <div
          className="bars"
          style={{ minWidth: r.rows.length * (r.rows.length > 4 ? 100 : 64) }}
        >
          {ticks.map((v, i) => (
            <i key={v} style={{ top: i * 25 + "%" }} />
          ))}
          {r.rows.map((row, i) => {
            const v = Number(row[y]),
              h = (Math.abs(v) / (step * 4 * scale)) * (negative ? 50 : 100);
            return (
              <div key={i} className="slot">
                <div
                  tabIndex={0}
                  className="bar"
                  style={{
                    background: colors[i % 4],
                    height: h + "%",
                    bottom: (negative ? (v < 0 ? 50 - h : 50) : 0) + "%",
                  }}
                  aria-label={String(row[x]) + " " + display(y, row[y])}
                >
                  <b style={v < 0 ? { top: "100%" } : { bottom: "100%" }}>
                    {prefix}
                    {amount(v / scale)}
                    {unit}
                  </b>
                  <span>{display(y, row[y])}</span>
                </div>
                <label title={String(row[x])}>{String(row[x])}</label>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function Answer({
  r,
  saved,
  toggle,
}: {
  r: Result;
  saved: boolean;
  toggle: () => void;
}) {
  const spec = r.chart_spec;
  const chart =
    spec &&
    r.rows.length > 0 &&
    r.rows.every(
      (row) => row[spec.y] !== null && Number.isFinite(Number(row[spec.y])),
    );
  const [tab, setTab] = useState(chart ? "Chart" : "Table");
  const [copied, copy] = useState("");
  const best =
    chart && spec
      ? r.rows.reduce((a, b) =>
          Number(a[spec.y]) >= Number(b[spec.y]) ? a : b,
        )
      : null;
  const one = r.rows.length === 1 && r.columns.length === 1;
  return (
    <article>
      <div className="heading">
        <div className="badge">
          <Sparkles size={21} />
        </div>
        <h2>{r.question}</h2>
        <button
          title={saved ? "Remove bookmark" : "Save question"}
          aria-pressed={saved}
          onClick={toggle}
        >
          <Bookmark fill={saved ? "currentColor" : "none"} />
        </button>
        {!!r.rows.length && (
          <button title="Download CSV" onClick={() => download(r)}>
            <Download />
          </button>
        )}
      </div>
      {r.report ? (
        <Report result={r.report} question={r.question} />
      ) : best && spec ? (
        <p className="summary">
          <strong>{String(best[spec.x])}</strong> had the highest{" "}
          {title(spec.y).toLowerCase()} at{" "}
          <strong>{display(spec.y, best[spec.y])}</strong>.{" "}
          {r.assumptions.join(" ")}
        </p>
      ) : one ? (
        <p className="summary">
          {title(r.columns[0])}{" "}
          <strong>{display(r.columns[0], r.rows[0][r.columns[0]])}</strong>
          {r.assumptions.length ? " · " : ""}
          {r.assumptions.join(" ")}
        </p>
      ) : (
        <p className="summary">{r.answer}</p>
      )}
      {r.sql && (
        <>
          <div className="toolbar">
            {[...(chart ? ["Chart"] : []), "Table", "SQL"].map((name) => (
              <button
                key={name}
                aria-pressed={tab === name}
                onClick={() => setTab(name)}
              >
                {name === "Chart" ? (
                  <ChartColumn />
                ) : name === "SQL" ? (
                  <Code2 />
                ) : (
                  <Table2 />
                )}
                {name}
              </button>
            ))}
            <small>
              {r.sample ? "Example result" : r.rows.length + " rows"}
            </small>
          </div>
          {tab === "Chart" ? (
            <Chart r={r} />
          ) : tab === "Table" ? (
            <div className="data">
              <table>
                <thead>
                  <tr>
                    {r.columns.map((k) => (
                      <th key={k}>{title(k)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {r.rows.map((row, i) => (
                    <tr key={i}>
                      {r.columns.map((k) => (
                        <td key={k}>{display(k, row[k])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="sql">
              <button
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(r.sql!);
                    copy("Copied");
                  } catch {
                    copy("Select text to copy");
                  }
                }}
              >
                {copied === "Copied" ? <Check /> : <Copy />}
                {copied || "Copy SQL"}
              </button>
              <pre>{r.sql}</pre>
            </div>
          )}
        </>
      )}
      {r.routing?.length && !r.sample ? (
        <details className="route-note">
          <summary>
            Why this route? · {r.routing.map((s) => s.tier).join(" → ")}
          </summary>
          {r.routing.map((s) => (
            <p key={s.tier}>
              <b>{s.model || "Local"}</b> · {s.reason} · {s.status} · {s.ms} ms
              · {s.tokens} tokens
            </p>
          ))}
          <Link href="/router">
            View Router <ArrowRight size={15} />
          </Link>
        </details>
      ) : null}
      {r.run_id && r.stored && !r.sample && <Feedback id={r.run_id} />}
      <footer>
        <ShieldCheck />
        Read-only{" "}
        {r.sample ? (
          " · Sample data"
        ) : (
          <>
            {" "}
            · {r.model || "Built-in rules"} · {r.tokens} tokens <Clock3 />
            {r.latency_ms} ms
            {r.run_id && <small className="run-id">Run {r.run_id}</small>}
            {r.run_id &&
              (r.stored ? (
                <Link
                  className="trace-link"
                  href={"/control-room?run=" + r.run_id}
                >
                  View trace <ArrowRight size={15} />
                </Link>
              ) : (
                <span>Trace unavailable</span>
              ))}
          </>
        )}
      </footer>
    </article>
  );
}

async function waitForService(onWait: () => void) {
  // Separate wake-up from the 55-second answer window. Never replay a POST.
  const deadline = Date.now() + 90000;
  const timer = window.setTimeout(onWait, 1500);
  try {
    while (Date.now() < deadline) {
      try {
        const res = await fetch("/api/ask", {
          cache: "no-store",
          signal: AbortSignal.timeout(
            Math.max(1, Math.min(15000, deadline - Date.now())),
          ),
        });
        if (res.ok && (await res.json()).ready === true) return true;
      } catch {
        // Allow transient network errors during startup.
      }
      onWait();
      await new Promise((resolve) => window.setTimeout(resolve, 3000));
    }
    return false;
  } finally {
    window.clearTimeout(timer);
  }
}

export default function Home() {
  const [q, setQ] = useState(""),
    [r, setR] = useState<Result>(initial),
    [busy, setBusy] = useState(false),
    [waking, setWaking] = useState(false),
    [error, setError] = useState("");
  const [history, setHistory] = useState<Result[]>([]),
    [saved, setSaved] = useState<Result[]>([]),
    [panel, setPanel] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const bookmarked = saved.some((s) => s.question === r.question);
  function open(name: string) {
    setPanel(name);
    dialog.current?.showModal();
  }
  function show(item: Result) {
    setR(item);
    setError("");
    setQ("");
    dialog.current?.close();
  }
  async function ask(question: string) {
    if (busy) return;
    if (!question.trim()) {
      input.current?.focus();
      return;
    }
    setBusy(true);
    setError("");
    setQ(question);
    try {
      const ready = await waitForService(() => setWaking(true));
      setWaking(false);
      if (!ready) {
        setError(
          "The service is still starting. Your question hasn’t been sent. Please try again.",
        );
        return;
      }
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.message || "Please try again.");
        return;
      }
      const item = {
        ...data,
        question,
        stored: res.headers.get("X-Run-Storage") === "stored",
      };
      remember(item.routing);
      show(item);
      setHistory((old) => [item, ...old].slice(0, 20));
    } catch {
      setError("Connection interrupted. Try again.");
    } finally {
      setBusy(false);
    }
  }
  const items = panel === "History" ? history : saved;
  return (
    <>
      <header>
        <div className="nav">
          <Link className="brand" href="/">
            <span>
              {colors.map((c, i) => (
                <i
                  key={c}
                  style={{ background: c, height: [18, 28, 22, 33][i] }}
                />
              ))}
            </span>
            Trustworthy
          </Link>
          <nav>
            <button className="active" onClick={() => input.current?.focus()}>
              <Sparkles />
              Ask AI
            </button>
            <button onClick={() => open("History")}>
              <History />
              History
            </button>
            <button onClick={() => open("Saved")}>
              <Bookmark />
              Saved
            </button>

            <Link className="room-link" href="/control-room">
              <Activity size={19} />
              Control Room
            </Link>
            <Link className="room-link" href="/evaluations">
              <ChartColumn size={19} />
              Evaluations
            </Link>
            <Link className="room-link" href="/router">
              Router
            </Link>
          </nav>
          <button
            aria-label="Retail dataset"
            className="dataset"
            onClick={() => open("Retail dataset")}
          >
            <Database />
            Retail dataset
            <ChevronDown size={15} />
          </button>
          <button title="Help" onClick={() => open("How to ask")}>
            <CircleHelp />
          </button>
        </div>
      </header>
      <main>
        <section className="hero">
          <h1>
            Ask your{" "}
            <em>
              data
              <svg viewBox="0 0 112 11" aria-hidden="true">
                <path
                  d="M3 8Q50 -1 109 6"
                  stroke="#ffbb22"
                  strokeWidth="5"
                  strokeLinecap="round"
                  fill="none"
                />
              </svg>
            </em>
          </h1>
          <p>Ask a question, compare regions or investigate a sales decline.</p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(q);
            }}
          >
            <Sparkles className="magic" />
            <input
              ref={input}
              aria-label="Retail question"
              maxLength={500}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Ask about your sales, orders or customers…"
              disabled={busy}
            />
            <button disabled={busy}>
              {busy ? (
                <>
                  <LoaderCircle className="spin" />
                  Asking
                </>
              ) : (
                <>
                  Ask AI <ArrowRight />
                </>
              )}
            </button>
          </form>
          {waking && (
            <p role="status">
              Starting the analytics service. Your question will be sent
              automatically.
            </p>
          )}
          <small className="privacy">
            Synthetic data only. Questions and SQL are logged privately for 30
            days. Keep personal details and secrets out.
          </small>
          <div className="chips">
            {[
              examples[0],
              {
                question:
                  "Which region led in net revenue and what was its top store?",
              },
              {
                question: "How many customers, orders and products do we have?",
              },
              { question: "Where did sales fall most, and what changed?" },
            ].map((ex, i) => {
              const Icon = icons[i];
              return (
                <button
                  key={ex.question}
                  disabled={busy}
                  onClick={() => ask(ex.question)}
                >
                  <Icon
                    style={{
                      color: ["#1365de", "#00835e", "#df433f", "#aa6d00"][i],
                    }}
                  />
                  {labels[i]}
                </button>
              );
            })}
          </div>
        </section>
        <div className="result" aria-live="polite">
          {error && <p role="alert">{error}</p>}
          {busy ? (
            <article>Checking your question and reading the dataset…</article>
          ) : (
            <Answer
              key={JSON.stringify(r)}
              r={r}
              saved={bookmarked}
              toggle={() =>
                setSaved((old) =>
                  bookmarked
                    ? old.filter((s) => s.question !== r.question)
                    : [r, ...old],
                )
              }
            />
          )}
        </div>
      </main>
      <dialog ref={dialog}>
        <div className="heading">
          <h2>{panel}</h2>
          <button title="Close" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </div>
        {panel === "Retail dataset" ? (
          <p>
            Synthetic retail data from January 2025 through November 2026.
            Includes regions, stores, customers, products, promotions, orders,
            order items and returns. All monetary values are in Indian rupees.
            “Last month” means November 2026.
          </p>
        ) : panel === "How to ask" ? (
          <p>
            Choose a suggested question or type a metric, region and time
            period. Try “Show sales in the South region last month”. Sales means
            net revenue after returns. Explore the table and SQL to check the
            answer. For a deeper look, ask “Why did sales fall in North?”
            Investigations compare November with October 2026. Custom questions
            may be sent to Groq or Gemini. Avoid entering sensitive information.
          </p>
        ) : (
          <>
            <p>
              {items.length
                ? "Available until you reload this page."
                : panel === "History"
                  ? "Questions you ask will appear here until you reload."
                  : "Use the bookmark on an answer to keep it here until you reload."}
            </p>
            {items.map((s, i) => (
              <button
                className="item"
                disabled={busy}
                key={i}
                onClick={() => show(s)}
              >
                {s.question}
                <ArrowRight />
              </button>
            ))}
            {!!items.length && (
              <button
                onClick={() =>
                  panel === "History" ? setHistory([]) : setSaved([])
                }
              >
                <Trash2 />
                Clear {panel.toLowerCase()}
              </button>
            )}
          </>
        )}
      </dialog>
    </>
  );
}
