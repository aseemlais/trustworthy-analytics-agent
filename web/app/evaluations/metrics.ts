export type Row = {
  id: string;
  split: string;
  type: string;
  status: string;
  passed: boolean;
  tokens: number;
  latency_ms: number;
};
export const unavailable = (r: Row) =>
  ["timeout", "unavailable"].includes(r.status);
export function summary(rows: Row[]) {
  const n = rows.length,
    passed = rows.filter((r) => r.passed).length,
    available = rows.filter((r) => !unavailable(r)).length;
  const times = rows.map((r) => r.latency_ms).sort((a, b) => a - b);
  return {
    n,
    passed,
    available,
    accuracy: n ? (100 * passed) / n : null,
    availability: n ? (100 * available) / n : null,
    correctness: available ? (100 * passed) / available : null,
    tokens: rows.reduce((s, r) => s + r.tokens, 0),
    mean: n ? times.reduce((s, v) => s + v, 0) / n : null,
    median: n
      ? (times[Math.floor((n - 1) / 2)] + times[Math.floor(n / 2)]) / 2
      : null,
  };
}
export function align(rows: Row[], reference: Row[]) {
  const byId = new Map(reference.map((r) => [r.id, r]));
  if (
    byId.size !== reference.length ||
    rows.length !== reference.length ||
    new Set(rows.map((r) => r.id)).size !== rows.length
  )
    throw Error("Different case sets");
  return rows.map((r) => {
    const b = byId.get(r.id);
    if (!b || r.type !== b.type || r.split !== b.split)
      throw Error("Different case sets");
    return b;
  });
}
export function importReport(source: string, baseline: Row[]) {
  const data = JSON.parse(source);
  if (
    !Array.isArray(data?.results) ||
    !data.results.length ||
    !["live", "rules"].includes(data.mode)
  )
    throw Error();
  const rows: Row[] = data.results.map((row: Row) => {
    const { id, split, type, status, passed, tokens, latency_ms } = row;
    if (
      typeof passed !== "boolean" ||
      ![tokens, latency_ms].every((x) => Number.isSafeInteger(x) && x >= 0) ||
      ![
        "ok",
        "unsafe",
        "ambiguous",
        "out_of_scope",
        "unavailable",
        "timeout",
        "error",
      ].includes(status) ||
      (passed && status !== (type === "answerable" ? "ok" : type))
    )
      throw Error();
    return { id, split, type, status, passed, tokens, latency_ms };
  });
  const splits = new Set(rows.map((r) => r.split));
  align(
    rows,
    baseline.filter((r) => splits.has(r.split)),
  );
  return { rows, mode: String(data.mode) };
}
