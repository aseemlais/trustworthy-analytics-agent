import { useState } from "react";
import {
  ArrowRight,
  ChartNoAxesColumn,
  CircleAlert,
  Layers3,
} from "lucide-react";
import data from "./models.json";
import e from "./eval.module.css";

const labels: Record<string, string[]> = {
  "openai/gpt-oss-120b": ["GPT-OSS 120B", "Groq", "#1864db"],
  "openai/gpt-oss-20b": ["GPT-OSS 20B", "Groq", "#00846b"],
  "gemini-3.1-flash-lite": ["Gemini 3.1 Flash Lite", "Google", "#8150bc"],
  "nvidia/nemotron-3.5-super-vl-120b-a12b": [
    "Nemotron 3.5 Super VL",
    "NVIDIA · 120B",
    "#bc5e00",
  ],
};
const stages = ["First attempt", "Latest result"];
const seconds = (ms: number) => (ms / 1000).toFixed(2) + " s";
const percent = (n: number, total: number) =>
  Number(((100 * n) / total).toFixed(2)) + "%";
function Switch({
  options,
  value,
  onChange,
  label,
}: {
  options: string[];
  value: number;
  onChange: (i: number) => void;
  label: string;
}) {
  return (
    <div className={e.tabs} role="group" aria-label={label}>
      {options.map((x, i) => (
        <button key={x} onClick={() => onChange(i)} aria-pressed={i === value}>
          {x}
        </button>
      ))}
    </div>
  );
}
export function Comparison() {
  const [stage, setStage] = useState(1);
  const [split, setSplit] = useState(0);
  const counts = data.counts[split];
  const rows = Object.entries(data.models).map(([id, run]) => {
    const [name, provider, color] = labels[id];
    const r = (stage ? run.latest : run.first)[split];
    const f: Partial<Record<string, number>> = r.failures;
    return { id, name, provider, color, r, f };
  });
  const total = rows[0].r.total;
  return (
    <>
      <div className={e.scope}>
        <Switch
          options={["All 200", "Dev 120", "Test 80"]}
          label="Benchmark split"
          value={split}
          onChange={setSplit}
        />
        <Switch
          label="Attempt"
          options={stages}
          value={stage}
          onChange={setStage}
        />
      </div>
      <section className={e.panel}>
        <div className={e.head}>
          <h2>
            <ChartNoAxesColumn size={20} />
            Model performance
          </h2>
          <small>Live benchmark · {total} cases per model</small>
        </div>
        <div className={e.leaders}>
          <div className={e.columns}>
            <span>Model</span>
            <span>Accuracy</span>
            <span>Passed</span>
            <span>Mean</span>
            <span>Median</span>
            <span>Tokens</span>
          </div>
          {rows.map(({ id, name, color, provider, r }) => (
            <div className={e.columns} key={id}>
              <div title={id}>
                <strong>{name}</strong>
                <small>{provider}</small>
              </div>
              <div className={e.bar}>
                <b>{r.accuracy_pct}%</b>
                <span>
                  <i
                    style={{ width: r.accuracy_pct + "%", background: color }}
                  />
                </span>
              </div>
              {[
                r.passed + " / " + total,
                seconds(r.mean_ms),
                seconds(r.median_ms),
                r.tokens.toLocaleString("en-US"),
              ].map((v, i) => (
                <div key={i}>
                  <small>{["Passed", "Mean", "Median", "Tokens"][i]}</small>
                  {v}
                </div>
              ))}
            </div>
          ))}
        </div>
        <p>
          {stage
            ? "Latest uses the last recorded attempt per case. Time and tokens exclude superseded attempts."
            : "First attempts include interruptions before recovery."}{" "}
          Each run includes local answers. The full benchmark has 20 locally
          handled cases.
        </p>
      </section>
      <div className={e.pair}>
        <section className={e.panel}>
          <h2>
            <Layers3 size={18} />
            Accuracy by difficulty
          </h2>
          <div className={e.matrix}>
            <span />
            {["Easy", "Medium", "Hard"].map((n, i) => (
              <small key={n}>
                {n} · {counts[i]}
              </small>
            ))}
          </div>
          {rows.map(({ name, r }) => (
            <div className={e.matrix} key={name}>
              <strong>{name}</strong>
              {r.difficulty.map((n, i) => (
                <div
                  key={i}
                  style={{
                    background:
                      "rgba(26,106,222," +
                      (0.035 + (0.17 * n) / counts[i]) +
                      ")",
                  }}
                >
                  {percent(n, counts[i])}
                  <small>
                    {n} / {counts[i]}
                  </small>
                </div>
              ))}
            </div>
          ))}
          <p>
            Each column includes every case at that difficulty in the selected
            split.
          </p>
        </section>
        <section className={e.panel}>
          <h2>
            <CircleAlert size={18} />
            Failure breakdown
          </h2>
          <div className={e.scroll}>
            <table>
              <thead>
                <tr>
                  {[
                    "Model",
                    "Result",
                    "Class",
                    "Error",
                    "Timeout",
                    "Offline",
                  ].map((n) => (
                    <th key={n}>{n}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map(({ name, f }) => (
                  <tr key={name}>
                    <td>{name}</td>
                    {[
                      "result",
                      "classification",
                      "error",
                      "timeout",
                      "unavailable",
                    ].map((k) => (
                      <td key={k}>{f[k] ?? 0}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            Result counts incorrect query results. Class counts unexpected
            response categories. Offline counts unavailable responses. Timeouts
            are separate.
          </p>
        </section>
      </div>
      <p className={e.foot}>
        This snapshot predates the SQL reliability changes. Accuracy counts a
        matching query result or expected classification as a pass. Each timeout
        and unavailable response counts as a miss.
      </p>
    </>
  );
}

export function Robustness() {
  const { robust, total, datasets } = data.replay;
  const names = [
    "Original",
    "Empty transactions",
    "No returns",
    "Split returns",
    "Date boundaries",
    "Ties",
    "Zero sales",
  ];
  return (
    <div className={e.pair}>
      <section className={e.panel}>
        <h2>SQL matching on all seven datasets</h2>
        <div className={e.outcome}>
          {robust.map((n, i) => (
            <div key={i}>
              <small>{i ? "After repairs" : "Original plans"}</small>
              <b>{percent(n, total)}</b>
              {n} / {total}
            </div>
          ))}
          <ArrowRight />
        </div>
        <p>
          Offline replay of 170 previously passing development queries from both
          GPT-OSS models and Gemini. A query must match the reference on every
          dataset. Some questions occur under more than one model.
        </p>
        <p>
          Local comparison SQL fixed 12 previously fragile plans. Arithmetic
          repairs fixed three more. Six plans still disagree on whether inactive
          groups should appear.
        </p>
        <p>
          These checks used saved SQL without new model calls. They do not
          measure live model accuracy.
        </p>
      </section>
      <section className={e.panel}>
        <h2>Matches by dataset</h2>
        <div className={e.scroll}>
          <table>
            <thead>
              <tr>
                <th>Dataset</th>
                <th>Before</th>
                <th>After</th>
              </tr>
            </thead>
            <tbody>
              {datasets.map(([a, b], i) => (
                <tr key={i}>
                  <td>{names[i]}</td>
                  <td>
                    {a} / {total}
                  </td>
                  <td>
                    {b} / {total}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
