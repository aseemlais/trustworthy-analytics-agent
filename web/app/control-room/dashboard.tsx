"use client";
import Link from "next/link";
import { useEffect, useState, useRef } from "react";
import {
  Activity,
  ArrowRight,
  Check,
  ChevronRight,
  CircleCheck,
  Clock3,
  Coins,
  Copy,
  ListFilter,
  LockKeyhole,
  RefreshCw,
  Search,
  Sparkles,
  Waypoints,
} from "lucide-react";
import s from "./room.module.css";

type Step = { stage: string; latency_ms: number; outcome: string };
type Run = {
  run_id: string;
  created_at: string;
  question: string;
  status: string;
  latency_ms: number;
  tokens: number;
  model: string | null;
  retries: number;
  error_code: string | null;
  steps: Step[];
};
const labels: Record<string, string> = {
  ok: "Success",
  ambiguous: "Clarification",
  unsafe: "Refused",
  out_of_scope: "Out of scope",
  unavailable: "Unavailable",
  timeout: "Timeout",
  error: "Error",
};
const names: Record<string, string> = {
  route: "Select route",
  provider: "Model request",
  backoff: "Wait to retry",
  combined: "Combined counts",
  dag: "Parallel counts",
  single: "Single count",
  sequential: "Sequential counts",
  regional: "Compare regions",
  investigate: "Investigate revenue",
  guard: "Validate SQL",
  database: "Query database",
  summarize: "Build answer",
  repair: "Repair SQL",
  classify: "Classify",
};
const failures = new Set(["error", "unavailable", "timeout"]);
const normal = new Set([
  "ok",
  "local",
  "groq",
  "cache_hit",
  "unsafe",
  "ambiguous",
  "out_of_scope",
]);
const hints: Record<string, string> = {
  provider_http_429:
    "The model provider rate-limited this request. Wait before retrying.",
  provider_timeout: "The AI service timed out. Try again shortly.",
  provider_budget:
    "The request ran out of time for another model call. Try a simpler question.",
  request_timeout: "The request ran out of time before the query could start.",
  provider_http_408: "The model request timed out. Try again shortly.",
  provider_http_504: "The model gateway timed out. Try again shortly.",
  database_connect_timeout:
    "The retail database took too long to connect. Retry after it wakes up.",
  provider_config: "Check the model configuration on Render.",
  provider_network: "The API could not reach the model provider.",
  database_timeout: "The query exceeded its time limit. Try a shorter period.",
  database_unavailable: "Check the Neon reader connection and permissions.",
  query_error: "The database rejected the query.",
  invalid_sql: "The SQL failed validation. Try a more specific question.",
};
const number = (v: number) => v.toLocaleString();
const displayTime = (d: string) =>
  new Date(d).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
function badge(r: Run) {
  return (
    <span
      className={s.badge}
      data-tone={
        r.status === "ok" ? "green" : failures.has(r.status) ? "red" : "amber"
      }
    >
      {labels[r.status] ?? r.status}
    </span>
  );
}
function Trace({ run: r }: { run: Run }) {
  const [copy, setCopy] = useState("");
  const id = r.run_id.replaceAll("-", "");
  const longest = Math.max(...r.steps.map((x) => x.latency_ms), 0);
  const total = r.steps.reduce((sum, x) => sum + x.latency_ms, 0);
  const slow = r.steps.find((x) => x.latency_ms === longest);
  const issue = r.error_code;
  return (
    <section className={s.detail} aria-label="Selected trace">
      <div className={s.row}>
        <h2>
          <Waypoints size={20} />
          Run trace
        </h2>
        {badge(r)}
      </div>
      <h3>{r.question}</h3>
      <p>
        {displayTime(r.created_at)} ·{" "}
        {r.model ||
          (r.steps.some((x) => x.stage === "provider")
            ? "Model unavailable"
            : "Built-in rules")}
      </p>
      <div className={s.mini}>
        {[
          ["Duration", number(r.latency_ms) + " ms"],
          ["Tokens", number(r.tokens)],
          ["Retries", number(r.retries)],
        ].map(([k, v]) => (
          <div key={k}>
            {k}
            <b>{v}</b>
          </div>
        ))}
      </div>
      {issue && (
        <div className={s.error}>
          <b>{issue.replaceAll("_", " ")}</b>
          {hints[issue] || "Check the failed step below before retrying."}
        </div>
      )}
      <div className={s.row}>
        <h4>Execution timeline</h4>
        <span>{r.steps.length} steps</span>
      </div>
      {r.steps.length === 0 ? (
        <p>No steps were recorded.</p>
      ) : (
        r.steps.map((x, i) => {
          const start = r.steps
            .slice(0, i)
            .reduce((n, v) => n + v.latency_ms, 0);
          return (
            <div
              className={s.step}
              key={i}
              data-failed={!normal.has(x.outcome)}
            >
              <div className={s.row}>
                <b>{names[x.stage] || x.stage}</b>
                <span>{number(x.latency_ms)} ms</span>
              </div>
              <div className={s.track}>
                <i
                  style={{
                    left: (start / Math.max(1, total)) * 100 + "%",
                    width: (x.latency_ms / Math.max(1, total)) * 100 + "%",
                  }}
                />
              </div>
              <small>
                {x.outcome === "ok"
                  ? "Completed"
                  : x.outcome.replaceAll("_", " ")}
              </small>
            </div>
          );
        })
      )}
      {slow && longest > 0 && (
        <div className={s.note}>
          Longest step · {names[slow.stage] || slow.stage} ({number(longest)}{" "}
          ms)
        </div>
      )}
      <div className={s.traceid}>
        <div className={s.row}>
          Langfuse trace ID
          <button
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(id);
                setCopy("Copied");
              } catch {
                setCopy("Select the ID below");
              }
            }}
          >
            {copy === "Copied" ? <Check /> : <Copy />}
            {copy || "Copy"}
          </button>
        </div>
        <code>{id}</code>
      </div>
    </section>
  );
}

export default function Dashboard({ initial }: { initial: string }) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [busy, setBusy] = useState(true),
    [error, setError] = useState(false);
  const [term, setTerm] = useState(""),
    [status, setStatus] = useState("all"),
    [days, setDays] = useState(30),
    [selected, setSelected] = useState(initial),
    [order, setOrder] = useState("new");
  const [stamp, setStamp] = useState(0);
  const target = useRef<HTMLDivElement>(null);
  async function refresh(signal?: AbortSignal) {
    setBusy(true);
    setError(false);
    try {
      const res = await fetch("/api/control-room", {
        cache: "no-store",
        signal,
      });
      if (!res.ok) throw Error();
      const data = await res.json();
      if (!Array.isArray(data)) throw Error();
      if (!signal?.aborted) {
        setRuns(data);
        setStamp(Date.now());
      }
    } catch {
      if (!signal?.aborted) {
        setError(true);
        setRuns([]);
      }
    } finally {
      if (!signal?.aborted) setBusy(false);
    }
  }
  useEffect(() => {
    const ctrl = new AbortController();
    void Promise.resolve().then(() => refresh(ctrl.signal));
    return () => ctrl.abort();
  }, []);
  const q = term.trim().toLowerCase();
  const list = runs.filter(
    (r) =>
      Date.parse(r.created_at) >= stamp - days * 86400000 &&
      (status === "all" ||
        (status === "failed" ? failures.has(r.status) : status === r.status)) &&
      [
        r.question,
        r.model,
        r.error_code,
        r.error_code?.replaceAll("_", " "),
        r.run_id,
        r.run_id.replaceAll("-", ""),
        ...r.steps.map((x) => x.outcome),
      ]
        .join(" ")
        .toLowerCase()
        .includes(q),
  );
  if (order === "slow") list.sort((a, b) => b.latency_ms - a.latency_ms);
  const chosen = list.find((r) => r.run_id === selected) || list[0];
  const count = list.length,
    ok = list.filter((r) => r.status === "ok").length,
    failed = list.filter((r) => failures.has(r.status)).length;
  const stats = [
    {
      label: "Total runs",
      value: number(count),
      icon: Activity,
      color: "#1867df",
      info: failed + " failed",
    },
    {
      label: "Success rate",
      value: count ? Number(((ok * 100) / count).toFixed(1)) + "%" : "—",
      icon: CircleCheck,
      color: "#008363",
      info: ok + " successful of " + count,
    },
    {
      label: "Avg. latency",
      value: count
        ? number(
            Math.round(list.reduce((n, r) => n + r.latency_ms, 0) / count),
          ) + " ms"
        : "—",
      icon: Clock3,
      color: "#b66505",
      info: "Agent time per run",
    },
    {
      label: "Total tokens",
      value: number(list.reduce((n, r) => n + r.tokens, 0)),
      icon: Coins,
      color: "#8053cd",
      info: "Reported by the model",
    },
  ];
  function reset() {
    setDays(30);
    setTerm("");
    setStatus("all");
    setOrder("new");
  }
  return (
    <>
      <header>
        <div className={"nav " + s.top}>
          <Link className="brand" href="/">
            <span>
              {["#3478ef", "#14b482", "#ffb923", "#f2595d"].map((c, i) => (
                <i
                  key={c}
                  style={{ background: c, height: [18, 28, 22, 33][i] }}
                />
              ))}
            </span>
            Trustworthy
          </Link>
          <Link href="/evaluations" className="eval-nav">
            Evaluations
          </Link>
          <Link href="/" className={s.ask}>
            <Sparkles size={17} />
            Ask AI
          </Link>
        </div>
      </header>
      <main className={s.room}>
        <div className={s.title}>
          <div>
            <h1>Control Room</h1>
            <p>
              <LockKeyhole size={14} />
              This browser only · Latest 100 stored runs
            </p>
          </div>
          <div className={s.tools}>
            <select
              aria-label="Time range"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              <option value={1}>Last 24 hours</option>
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
            </select>
            <button onClick={() => refresh()} disabled={busy}>
              <RefreshCw size={16} />
              {busy ? "Loading…" : "Refresh"}
            </button>
          </div>
        </div>
        {error ? (
          <div className={s.empty} role="alert">
            <h2>Run history is unavailable</h2>
            <p>Refresh to retry. Your questions can still be answered.</p>
          </div>
        ) : busy && !stamp ? (
          <div className={s.empty} role="status">
            Loading private runs…
          </div>
        ) : (
          <>
            {selected && !runs.some((r) => r.run_id === selected) && (
              <p role="status" className={s.notice}>
                That trace is unavailable in this browser’s recent history.
              </p>
            )}
            <div className={s.stats}>
              {stats.map(({ icon: Icon, label, value, color, info }) => (
                <div key={label}>
                  <div>
                    <span style={{ color, background: color + "10" }}>
                      <Icon size={19} />
                    </span>
                    {label}
                  </div>
                  <b>{value}</b>
                  <p>{info}</p>
                </div>
              ))}
            </div>
            {runs.length === 0 ? (
              <section className={s.empty}>
                <Waypoints size={42} color="#1867df" />
                <h2>No runs in this browser yet</h2>
                <p>
                  Ask a retail question to see its timing, model usage and
                  execution steps. Preview examples are excluded.
                </p>
                <Link className={s.ask} href="/">
                  Ask a question <ArrowRight size={17} />
                </Link>
              </section>
            ) : (
              <>
                <div className={s.filters}>
                  <label>
                    <Search size={17} />
                    <input
                      type="search"
                      placeholder="Search question, error or trace ID"
                      aria-label="Search runs"
                      value={term}
                      onChange={(e) => setTerm(e.target.value)}
                    />
                  </label>
                  <select
                    aria-label="Status"
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                  >
                    <option value="all">All statuses</option>
                    <option value="failed">All failures</option>
                    {Object.entries(labels).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Sort runs"
                    value={order}
                    onChange={(e) => setOrder(e.target.value)}
                  >
                    <option value="new">Newest first</option>
                    <option value="slow">Slowest first</option>
                  </select>
                  <button onClick={reset}>
                    <ListFilter />
                    Reset
                  </button>
                </div>
                {chosen ? (
                  <div className={s.split}>
                    <section className={s.feed}>
                      <div className={s.row}>
                        <h2>Recent runs</h2>
                        <span>
                          {count} of {runs.length}
                        </span>
                      </div>
                      <div className={s.scroll}>
                        {list.map((r) => (
                          <button
                            key={r.run_id}
                            aria-pressed={r === chosen}
                            onClick={() => {
                              setSelected(r.run_id);
                              window.history.replaceState(
                                null,
                                "",
                                "?run=" + r.run_id,
                              );
                              if (window.innerWidth <= 900)
                                target.current?.scrollIntoView({
                                  block: "start",
                                });
                            }}
                          >
                            <span className={s.query}>
                              <b>{r.question}</b>
                              <span>
                                {displayTime(r.created_at)} · {number(r.tokens)}{" "}
                                tokens
                              </span>
                            </span>
                            {badge(r)}
                            <span className={s.time}>
                              {number(r.latency_ms)} ms
                            </span>
                            <ChevronRight size={16} />
                          </button>
                        ))}
                      </div>
                    </section>
                    <div ref={target}>
                      <Trace run={chosen} key={chosen.run_id} />
                    </div>
                  </div>
                ) : (
                  <section className={s.empty}>
                    <h2>No matching runs</h2>
                    <button onClick={reset}>Clear filters</button>
                  </section>
                )}
                <p className={s.caption}>
                  Success rate counts “ok” responses across all filtered runs.
                  Clarifications, refusals and out-of-scope requests are
                  separate from failures. Answer accuracy is evaluated
                  separately.
                </p>
              </>
            )}
          </>
        )}
      </main>
    </>
  );
}
