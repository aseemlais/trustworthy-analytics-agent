import { useState } from "react";
import { align, importReport, summary, type Row } from "./metrics";
import offline from "./offline.json";
import data from "./reports.json";
import full from "./task18.json";
import e from "./eval.module.css";

const extended =
  "1f06838cffb8d406d742d684da4b612def8b176c117661895b8b0d24c76508e3";
async function read(file: File) {
  if (!file.size || file.size > 1000000) throw Error();
  const source = await file.text();
  const { benchmark_sha256: hash, results } = JSON.parse(source);
  const cases =
    hash === offline.benchmark_sha256
      ? data.current
      : hash === extended
        ? full.first
        : null;
  if (!cases || !Array.isArray(results)) throw Error();
  const ids = new Set(results.map((r) => r.id));
  const report = importReport(
    source,
    cases.filter((r) => ids.has(r.id)),
  );
  if (report.mode === "rules" && report.rows.some((r) => r.tokens))
    throw Error();
  return { ...report, hash };
}

type Pair = { before: Row[]; after: Row[]; mode: string };
const snapshot = {
  before: data.current,
  after: offline.results,
  mode: "rules",
};
const delta = (v: number) => (v > 0 ? "+" : "") + Number(v.toFixed(1));
export default function Regression() {
  const [pair, setPair] = useState<Pair>(snapshot);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { before, after, mode } = pair;
  const a = summary(before),
    b = summary(after);
  const changed = after.filter((r, i) => r.passed !== before[i].passed);
  const gains = changed.filter((r) => r.passed),
    losses = changed.filter((r) => !r.passed);
  const rules = mode === "rules";
  return (
    <>
      <div className={e.scope}>
        <h2>
          {pair === snapshot ? "Offline snapshot" : "Private comparison"} ·{" "}
          {b.n} matched cases
        </h2>
        <a
          className="trace-link"
          href="https://github.com/aseemlais/trustworthy-analytics-agent/actions/workflows/ci.yml"
        >
          View CI history ↗
        </a>
      </div>
      <div className={e.grid}>
        <section className={e.panel}>
          <h2>{rules ? "Local rule coverage" : "Live model results"}</h2>
          <p>
            {pair === snapshot
              ? "Task 13 baseline → Task 30 local run. This snapshot stays fixed between releases."
              : "Baseline → candidate. Only the cases in your files are included."}
          </p>
          <div className={e.measures}>
            {[
              ["Metric", "Baseline", "Candidate", "Change"],
              ["Passed", a.passed, b.passed, delta(b.passed - a.passed)],
              [
                rules ? "Outside rules" : "Unavailable",
                a.n - a.available,
                b.n - b.available,
                delta(a.available - b.available),
              ],
              [
                "Mean ms",
                a.mean!.toFixed(1),
                b.mean!.toFixed(1),
                delta(b.mean! - a.mean!),
              ],
              ["Tokens", a.tokens, b.tokens, delta(b.tokens - a.tokens)],
            ].map((row) => (
              <div key={row[0]}>
                {row.map((value, i) => (
                  <span key={i}>{value}</span>
                ))}
              </div>
            ))}
          </div>
          <p>
            {rules
              ? "CI runs without model calls. Questions outside rule coverage normally return unavailable."
              : "Live runs are manual. Timeouts and unavailable responses count as misses."}{" "}
            Timing includes all cases and can vary by machine.
          </p>
        </section>
        <section className={e.panel} aria-live="polite">
          <h2>Case changes</h2>
          <div className={e.flips}>
            <strong>
              {gains.length} {gains.length === 1 ? "gain" : "gains"}
            </strong>
            <strong>
              {losses.length}{" "}
              {losses.length === 1 ? "regression" : "regressions"}
            </strong>
          </div>
          {changed.length === 0 ? (
            <p>Every case kept its pass or fail result.</p>
          ) : (
            <>
              <p>New passes</p>
              <b>{gains.map((r) => r.id).join(", ") || "None"}</b>
              <p>New failures</p>
              <b>{losses.map((r) => r.id).join(", ") || "None"}</b>
            </>
          )}
          <p>
            CI fails if a previously passing baseline case fails, even when
            another case improves.
          </p>
        </section>
      </div>
      <section className={e.panel}>
        <h2>Compare two reports</h2>
        <p>
          Choose two CI artifacts (unzipped JSON) or two manual evaluator
          reports with the same benchmark, mode and case set. Files stay in this
          tab.
        </p>
        <form
          className={e.reportFiles}
          onReset={() => {
            setError("");
            setPair(snapshot);
          }}
          onChange={() => {
            setError("");
            setPair(snapshot);
          }}
          onSubmit={async (ev) => {
            ev.preventDefault();
            const files = new FormData(ev.currentTarget);
            setBusy(true);
            try {
              const [base, candidate] = await Promise.all(
                ["Baseline", "Candidate"].map((k) =>
                  read(files.get(k) as File),
                ),
              );
              if (base.hash !== candidate.hash || base.mode !== candidate.mode)
                throw Error();
              setPair({
                before: align(candidate.rows, base.rows),
                after: candidate.rows,
                mode: base.mode,
              });
              setError("");
            } catch {
              setPair(snapshot);
              setError(
                "Cannot compare these files. Check the benchmark fingerprint, mode and unique case IDs. The offline snapshot is shown.",
              );
            } finally {
              setBusy(false);
            }
          }}
        >
          {["Baseline", "Candidate"].map((k) => (
            <label key={k}>
              {k}
              <input
                type="file"
                name={k}
                accept=".json"
                required
                disabled={busy}
              />
            </label>
          ))}
          <button type="submit" disabled={busy}>
            Compare
          </button>
          <button type="reset" disabled={busy}>
            Reset
          </button>
        </form>
        {error && <p role="alert">{error}</p>}
      </section>
    </>
  );
}
