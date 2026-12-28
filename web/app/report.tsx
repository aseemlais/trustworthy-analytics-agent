"use client";
import { Download, Printer } from "lucide-react";
import "./analysis/workspace.css";
type Mode = "counts" | "regional" | "investigate";
type Row = Record<string, number | string>;
export type Result = {
  queries: string[];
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
                <td key={k} data-label={label(k)}>
                  {r[k]}
                </td>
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
export function Report({
  result: r,
  question,
}: {
  result: Result;
  question: string;
}) {
  const d = r.data;
  const ranked = (rows: Row[]) =>
    rows.map((x) => ({
      group: x.region ?? "Store " + x.store_id,
      october: fmt(x.october),
      november: fmt(x.november),
      change: fmt(x.change),
    }));
  return (
    <div id="report27" className="ws27">
      <div className="line27">
        <strong>
          {r.mode === "counts"
            ? "Full dataset"
            : label(r.plan.metric ?? "Net revenue") +
              " · INR · Nov vs Oct 2026"}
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

      <p>{r.summary}</p>
      {r.mode === "investigate" ? (
        d.actual ? (
          <Grid rows={ranked([d.actual as Row])} />
        ) : (
          <Investigation d={d} />
        )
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
      <details>
        <summary>
          Execution plan and SQL · {r.trace.reads}{" "}
          {r.trace.reads === 1 ? "read" : "reads"}
        </summary>
        <div className="steps27">
          {r.trace.steps.map((s, i) => (
            <span key={s}>
              {i + 1} · {s === "dag" ? "Parallel DAG" : label(s)}
            </span>
          ))}
        </div>
        <pre>{JSON.stringify(r.plan, null, 2)}</pre>
        {r.queries.map((sql, i) => (
          <pre key={i}>{sql}</pre>
        ))}
      </details>
    </div>
  );
}
