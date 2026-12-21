import test from "node:test";
import assert from "node:assert/strict";
import data from "../app/evaluations/reports.json" with { type: "json" };
import { summary, align, importReport } from "../app/evaluations/metrics.ts";
test("first attempts remain separate from retry", () => {
  const result = summary(data.live);
  assert.equal(result.n, 40);
  assert.equal(result.accuracy, 92.5);
  assert.equal(result.availability, 95);
  assert.equal(result.correctness, (100 * 37) / 38);
  assert.equal(result.tokens, 12128);
  assert.equal(result.median, 914);
  assert.deepEqual(
    data.live.filter((r) => !r.passed).map((r) => r.id),
    ["q019", "q024", "q030"],
  );
  assert.equal(summary(data.retry).passed, 2);
  assert.equal(
    summary(data.live.filter((r) => r.split === "test")).accuracy,
    93.75,
  );
});
test("compare only identical unique IDs and splits", () => {
  assert.equal(align(data.live, data.current.toReversed())[0].id, "q001");
  assert.throws(() => align(data.live, data.retry));
  assert.throws(() =>
    align(
      data.live,
      data.current.map((r) => ({ ...r, split: "test" })),
    ),
  );
  assert.throws(() =>
    align(
      data.live,
      data.live.map(() => data.live[0]),
    ),
  );
});
test("zero available cases have no correctness score", () => {
  assert.equal(summary([]).accuracy, null);
  assert.equal(
    summary([{ ...data.live[0], status: "timeout", passed: false }])
      .correctness,
    null,
  );
});
test("local import accepts full splits and discards extra fields", () => {
  const read = (results) =>
    importReport(JSON.stringify({ mode: "live", results }), data.live);
  const dev = data.live.filter((r) => r.split === "dev");
  assert.deepEqual(read(dev.map((r) => ({ ...r, sql: "private" }))).rows, dev);
  assert.throws(() => read(data.retry));
  assert.throws(() => read(dev.map((r) => ({ ...r, tokens: -1 }))));
});
import full from "../app/evaluations/task18.json" with { type: "json" };
test("Task 18 preserves scored misses and resolves service failures only", () => {
  const before = align(full.resolved, full.first);
  assert.equal(before.length, 200);
  assert.equal(summary(before).available, 106);
  assert.equal(summary(before).passed, 92);
  assert.equal(summary(full.resolved).passed, 168);
  assert.equal(summary(full.resolved).available, 200);
  assert.equal(
    summary(full.resolved.filter((r) => r.split === "test")).accuracy,
    80,
  );
  before.forEach((r, i) => {
    if (!["unavailable", "timeout"].includes(r.status))
      assert.deepEqual(full.resolved[i], r);
  });
  assert.equal(align(full.rules, before).length, 200);
});
