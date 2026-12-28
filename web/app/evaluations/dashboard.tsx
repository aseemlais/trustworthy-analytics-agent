"use client";
import Link from "next/link";
import { useState, useRef } from "react";
import {
  Target,
  Activity,
  Clock3,
  Coins,
  Upload,
  FlaskConical,
  Sparkles,
  CheckCheck,
} from "lucide-react";
import Regression from "./regression";
import { Comparison, Robustness } from "./comparison";
import full from "./task18.json";
import data from "./reports.json";
import { align, summary, unavailable, importReport, type Row } from "./metrics";
import s from "../control-room/room.module.css";
import e from "./eval.module.css";

const types: Record<string, string> = {
  answerable: "Answerable",
  ambiguous: "Ambiguous",
  unsafe: "Unsafe",
  out_of_scope: "Out of scope",
};
const pct = (n: number | null) =>
  n === null ? "—" : Number(n.toFixed(2)) + "%";
const ms = (n: number | null) =>
  n === null ? "—" : Number(n.toFixed(1)) + " ms";
const num = (n: number) => n.toLocaleString("en-US");
const diff = (n: number) => (n > 0 ? "+" : "") + Number(n.toFixed(2));
const retryOriginal = data.live.filter((r) =>
  data.retry.some((x) => x.id === r.id),
);
function diagnosis(r: Row, rules: boolean) {
  if (r.passed) return "Matched the reference";
  if (r.status === "timeout") return "Request timed out";
  if (unavailable(r))
    return rules
      ? "Outside rule coverage"
      : data.live.includes(r) && retryOriginal.includes(r)
        ? "Rate limited · passed on retry"
        : "Service unavailable";
  if (r.status === "ok" && r.type === "answerable")
    return "Query ran · result mismatch";
  return r.status === "error"
    ? "Processing error"
    : "Returned " + r.status.replaceAll("_", " ");
}
export default function Dashboard() {
  const [view, setView] = useState("Model comparison");
  const [key, setKey] = useState("resolved"),
    [split, setSplit] = useState("all"),
    [filter, setFilter] = useState("miss"),
    [category, setCategory] = useState("all"),
    [error, setError] = useState("");
  const [local, setLocal] = useState<ReturnType<typeof importReport> | null>(
    null,
  );
  const file = useRef<HTMLInputElement>(null);
  const reports: Record<
    string,
    { name: string; rows: Row[]; base: Row[]; against: string; rules: boolean }
  > = {
    resolved: {
      name: "Task 18 · After recovery",
      rows: full.resolved,
      base: full.first,
      against: "first attempts",
      rules: false,
    },
    first: {
      name: "Task 18 · First attempts",
      rows: full.first,
      base: full.rules,
      against: "Task 18 rules",
      rules: false,
    },
    rules18: {
      name: "Task 18 · Rules only",
      rows: full.rules,
      base: full.first,
      against: "first attempts",
      rules: true,
    },
    live: {
      name: "Task 7 · Live",
      rows: data.live,
      base: data.baseline,
      against: "Task 7 rules",
      rules: false,
    },
    current: {
      name: "Task 13 · Rules only",
      rows: data.current,
      base: data.baseline,
      against: "Task 7 rules",
      rules: true,
    },
    baseline: {
      name: "Task 7 · Rules only",
      rows: data.baseline,
      base: data.live,
      against: "Task 7 live",
      rules: true,
    },
    retry: {
      name: "Task 7 · Retry only",
      rows: data.retry,
      base: retryOriginal,
      against: "Original attempts",
      rules: false,
    },
  };
  const expanded = (local?.rows.length ?? 0) > 40;
  if (local)
    reports.local = {
      name: "Imported · " + local.mode,
      rows: local.rows,
      base: (expanded
        ? local.mode === "live"
          ? full.resolved
          : full.rules
        : local.mode === "live"
          ? data.live
          : data.baseline
      ).filter((r) => local.rows.some((x) => r.id === x.id)),
      against: expanded
        ? local.mode === "live"
          ? "Task 18 after recovery"
          : "Task 18 rules"
        : "Task 7 " + local.mode,
      rules: local.mode === "rules",
    };
  const report = reports[key];
  const subset = (r: Row) => split === "all" || r.split === split;
  const rows = report.rows.filter(subset);
  const before = align(rows, report.base.filter(subset));
  const a = summary(rows),
    b = summary(before);
  const gains = rows.filter((r, i) => r.passed && !before[i].passed).length;
  const drops = rows.filter((r, i) => !r.passed && before[i].passed).length;
  const cards = [
    [
      "Accuracy",
      pct(a.accuracy),
      a.passed + " / " + a.n + " passed",
      Target,
      "#1364df",
    ],
    [
      "Availability",
      pct(a.availability),
      a.n - a.available + " unavailable",
      Activity,
      "#008465",
    ],
    [
      "Correct when available",
      pct(a.correctness),
      a.passed + " / " + a.available + " available",
      CheckCheck,
      "#8552c4",
    ],
    ["Mean latency", ms(a.mean), "Median " + ms(a.median), Clock3, "#ab5904"],
    ["Total tokens", num(a.tokens), "Reported usage", Coins, "#126986"],
  ] as const;
  const visible = rows.filter(
    (r, i) =>
      (category === "all" || category === r.type) &&
      (filter === "all" ||
        (filter === "miss" && !r.passed) ||
        (filter === "changed" && r.passed !== before[i].passed) ||
        (filter === "wrong" && !r.passed && !unavailable(r)) ||
        (filter === "unavailable" && unavailable(r))),
  );
  function change(k: string, sp = "all") {
    setKey(k);
    setSplit(sp);
    setCategory("all");
    setFilter(k === "retry" ? "all" : "miss");
    setError("");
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
          <Link href="/control-room" className="eval-nav">
            Control Room
          </Link>
          <Link href="/" className={s.ask}>
            <Sparkles size={17} />
            Ask AI
          </Link>
        </div>
      </header>
      <main className={s.room + " " + e.main}>
        <div className={s.title}>
          <div>
            <h1>Evaluations</h1>
            <p>
              <FlaskConical size={16} />
              200 approved cases · 120 development · 80 held out
              <Link className="trace-link" href="/review">
                Review Queue
              </Link>
            </p>
          </div>
        </div>
        <div className={e.views} role="group" aria-label="Evaluation view">
          {[
            "Model comparison",
            "SQL robustness",
            "Regression tracking",
            "Earlier reports & import",
          ].map((v) => (
            <button
              key={v}
              aria-pressed={view === v}
              onClick={() => setView(v)}
            >
              {v}
            </button>
          ))}
        </div>
        {view === "Model comparison" ? (
          <Comparison />
        ) : view === "SQL robustness" ? (
          <Robustness />
        ) : view === "Regression tracking" ? (
          <Regression />
        ) : (
          <>
            <div className={s.title}>
              <h2>Earlier reports</h2>
              <div className={s.tools}>
                <select
                  aria-label="Benchmark report"
                  value={key}
                  onChange={(ev) => change(ev.target.value)}
                >
                  {Object.entries(reports).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v.name}
                    </option>
                  ))}
                </select>
                <button onClick={() => file.current?.click()}>
                  <Upload size={16} />
                  Open JSON
                </button>
                <input
                  type="file"
                  hidden
                  ref={file}
                  accept=".json"
                  onChange={async (ev) => {
                    const f = ev.target.files?.[0];
                    ev.target.value = "";
                    if (!f) return;
                    try {
                      if (f.size > 1000000) throw Error();
                      const source = await f.text();
                      const parsed = importReport(
                        source,
                        JSON.parse(source)?.results?.length > 40
                          ? full.first
                          : data.live,
                      );
                      setLocal(parsed);
                      change("local");
                    } catch {
                      setError(
                        "Use an evaluator JSON file under 1 MB with one complete development or test split, or both. Each case ID must appear once.",
                      );
                    }
                  }}
                />
              </div>
            </div>
            {error && (
              <p role="alert" className={s.error}>
                {error}
              </p>
            )}
            <div className={e.scope}>
              <div className={e.tabs}>
                {["all", "dev", "test"].map((sp) => {
                  const count = report.rows.filter(
                    (r) => sp === "all" || r.split === sp,
                  ).length;
                  if (
                    !count ||
                    (sp === "all" &&
                      new Set(report.rows.map((r) => r.split)).size === 1)
                  )
                    return null;
                  return (
                    <button
                      key={sp}
                      aria-pressed={
                        split === sp ||
                        (split === "all" && count === report.rows.length)
                      }
                      onClick={() => change(key, sp)}
                    >
                      {sp === "all"
                        ? "All"
                        : sp === "dev"
                          ? "Development"
                          : "Test"}{" "}
                      <span>{count}</span>
                    </button>
                  );
                })}
              </div>
              <p>
                {key === "local"
                  ? "Local file · stays in this tab"
                  : key === "resolved"
                    ? "First available outcome per case · Only service failures retried · openai/gpt-oss-120b"
                    : report.rules
                      ? "Model disabled · unavailable includes unsupported questions"
                      : key === "retry"
                        ? "Two development retries · excluded from original scores"
                        : "Historical results · openai/gpt-oss-120b"}
              </p>
            </div>
            <div className={s.stats + " " + e.cards}>
              {cards.map(([label, value, detail, Icon, color]) => (
                <div key={label}>
                  <div>
                    <span style={{ color, background: color + "10" }}>
                      <Icon size={18} />
                    </span>
                    {label}
                  </div>
                  <b>{value}</b>
                  <p>{detail}</p>
                </div>
              ))}
            </div>
            <div className={e.grid}>
              <section className={e.panel}>
                <h2>Accuracy by question type</h2>
                <div className={e.legend}>
                  <span>Passed</span>
                  <span>Available miss</span>
                  <span>Unavailable</span>
                </div>
                {Object.entries(types).map(([k, v]) => {
                  const x = summary(rows.filter((r) => r.type === k));
                  if (!x.n) return null;
                  return (
                    <div
                      className={e.bar}
                      key={k}
                      title={
                        x.passed +
                        " passed, " +
                        (x.available - x.passed) +
                        " available misses, " +
                        (x.n - x.available) +
                        " unavailable"
                      }
                    >
                      <span>{v}</span>
                      <div>
                        <i style={{ width: pct(x.accuracy) }} />
                        <i
                          style={{
                            width: pct((100 * (x.available - x.passed)) / x.n),
                          }}
                        />
                      </div>
                      <small>
                        {x.passed}/{x.n}
                      </small>
                      <b>{pct(x.accuracy)}</b>
                    </div>
                  );
                })}
              </section>
              <section className={e.panel}>
                <h2>Comparison</h2>
                <p>
                  Against {report.against} · {a.n} matched IDs · Baseline →
                  change
                </p>
                <div className={e.changes}>
                  <b>{gains} gained</b>
                  <b>{drops} lost</b>
                  <span>{a.n - gains - drops} unchanged</span>
                </div>
                {[
                  [
                    "Accuracy",
                    pct(b.accuracy),
                    diff((a.accuracy ?? 0) - (b.accuracy ?? 0)) + " pp",
                  ],
                  [
                    "Availability",
                    pct(b.availability),
                    diff((a.availability ?? 0) - (b.availability ?? 0)) + " pp",
                  ],
                  [
                    "Correct when available",
                    pct(b.correctness),
                    a.correctness === null || b.correctness === null
                      ? "—"
                      : diff(a.correctness - b.correctness) + " pp",
                  ],
                  [
                    "Mean latency",
                    ms(b.mean),
                    diff((a.mean ?? 0) - (b.mean ?? 0)) + " ms",
                  ],
                  ["Tokens", num(b.tokens), diff(a.tokens - b.tokens)],
                ].map(([name, base, delta]) => (
                  <div className={e.delta} key={name}>
                    <span>{name}</span>
                    <span>{base}</span>
                    <b>{delta}</b>
                  </div>
                ))}
              </section>
            </div>
            <section className={e.panel + " " + e.cases}>
              <div className={e.head}>
                <h2>
                  Case results{" "}
                  <small>
                    {visible.length} of {a.n}
                  </small>
                </h2>
                <div>
                  <select
                    value={category}
                    aria-label="Question type"
                    onChange={(ev) => setCategory(ev.target.value)}
                  >
                    <option value="all">All types</option>
                    {Object.entries(types).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                  <select
                    value={filter}
                    aria-label="Outcome"
                    onChange={(ev) => setFilter(ev.target.value)}
                  >
                    <option value="miss">All misses</option>
                    <option value="wrong">Available misses</option>
                    <option value="unavailable">Unavailable</option>
                    <option value="changed">Changed results</option>
                    <option value="all">All cases</option>
                  </select>
                </div>
              </div>
              {visible.length ? (
                <div className={e.table}>
                  <table>
                    <thead>
                      <tr>
                        {[
                          "Case",
                          "Type",
                          "Outcome",
                          "Diagnosis",
                          "Baseline",
                          "Latency",
                          "Tokens",
                        ].map((t) => (
                          <th key={t}>{t}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {visible.map((r) => (
                        <tr key={r.id}>
                          <td>
                            <b>{r.id}</b> · {r.split}
                          </td>
                          <td>{types[r.type]}</td>
                          <td>
                            <span
                              className={s.badge}
                              data-tone={
                                r.passed
                                  ? "green"
                                  : unavailable(r)
                                    ? "amber"
                                    : "red"
                              }
                            >
                              {r.passed
                                ? "Passed"
                                : unavailable(r)
                                  ? "Unavailable"
                                  : "Miss"}
                            </span>
                          </td>
                          <td>{diagnosis(r, report.rules)}</td>
                          <td>
                            {before[rows.indexOf(r)].passed
                              ? "Passed"
                              : unavailable(before[rows.indexOf(r)])
                                ? "Unavailable"
                                : "Miss"}
                          </td>
                          <td>{num(r.latency_ms)} ms</td>
                          <td>{num(r.tokens)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p>No cases match these filters.</p>
              )}
            </section>
            <p className={e.foot}>
              Accuracy includes every case in the selected split. Availability
              excludes timeouts and unavailable responses. Changes in rates use
              percentage points (pp). Latency and tokens cover only the selected
              outcomes in the selected report. Open an evaluator JSON file for a
              private comparison in this tab.
            </p>
          </>
        )}
      </main>
    </>
  );
}
