export type Step = {
  tier: string;
  model: string | null;
  status: string;
  reason: string;
  ms: number;
  tokens: number;
};
export type Entry = { time: number; steps: Step[] };
const key = "retail.routes.v1";

export function recent(): Entry[] {
  try {
    const rows = JSON.parse(sessionStorage.getItem(key) || "[]");
    return Array.isArray(rows)
      ? rows.filter(
          (r) =>
            Array.isArray(r?.steps) &&
            r.steps.every(
              (s: Step) =>
                typeof s?.tier === "string" &&
                typeof s.reason === "string" &&
                typeof s.status === "string" &&
                (typeof s.model === "string" || s.model === null) &&
                Number.isFinite(s.ms) &&
                Number.isFinite(s.tokens),
            ),
        )
      : [];
  } catch {
    return [];
  }
}

export function remember(steps?: Step[]) {
  if (!steps?.length) return;
  try {
    sessionStorage.setItem(
      key,
      JSON.stringify([{ time: Date.now(), steps }, ...recent()].slice(0, 20)),
    );
  } catch {
    /* Storage is optional for answering questions. */
  }
}
