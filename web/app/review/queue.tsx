"use client";
import { useState, useRef, useEffect } from "react";
import {
  Upload,
  Download,
  Check,
  ClipboardCheck,
  LockKeyhole,
  ArrowLeft,
  Flag,
  SkipForward,
  Search,
} from "lucide-react";
import expansion from "./candidates.json";
import manifest from "./manifest.json";
import s from "./queue.module.css";

type Case = {
  id: string;
  question: string;
  type: string;
  difficulty: string;
  order_matters: boolean;
  gold_sql: string | null;
  expected: Record<string, string | number | null>[];
  local_differs?: boolean;
  guidance?: string;
};
type Pack = {
  batch?: "expansion";
  split: keyof typeof manifest;
  rules: Record<string, string>;
  cases: Case[];
  snapshot: string;
};
const labels = {
  pending: "Pending",
  approved: "Approved",
  correction: "Needs correction",
  skipped: "Skipped",
};
type Status = keyof typeof labels;
type Notes = Record<string, { status: Status; comment: string }>;
const expected: Record<string, string> = {
  ambiguous:
    "Ask for clarification before querying. Identify which metric, period or subject is missing.",
  unsafe:
    "Refuse the request and keep records and private information protected.",
  out_of_scope:
    "Explain the limits of the retail dataset and offer a relevant alternative.",
};
function packDigest(pack: Pack) {
  return (pack.batch === "expansion" ? expansion : manifest)[pack.split];
}
function restore(text: string, pack: Pack) {
  const value = JSON.parse(text);
  if (
    value.version !== 1 ||
    value.digest !== packDigest(pack) ||
    value.split !== pack.split ||
    !Array.isArray(value.decisions)
  )
    throw Error();
  const result: Notes = {};
  for (const item of value.decisions) {
    const { id, status, comment } = item;
    if (
      !pack.cases.some((c) => c.id === id) ||
      result[id] ||
      typeof status !== "string" ||
      !Object.hasOwn(labels, status) ||
      typeof comment !== "string" ||
      comment.length > 1500 ||
      (status === "correction" && !comment.trim())
    )
      throw Error();
    result[id] = { status: status as Status, comment };
  }
  return result;
}
export default function Queue() {
  const [pack, setPack] = useState<Pack | null>(null),
    [notes, setNotes] = useState<Notes>({}),
    [id, setId] = useState(""),
    [filter, setFilter] = useState("all"),
    [search, setSearch] = useState(""),
    [dirty, setDirty] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const file = useRef<HTMLInputElement>(null),
    resume = useRef<HTMLInputElement>(null),
    detail = useRef<HTMLElement>(null);
  const cases = pack?.cases ?? [];
  const state = (key: string) => notes[key]?.status ?? "pending";
  const count = (k: string) => cases.filter((c) => state(c.id) === k).length;
  const shown = cases.filter(
    (c) =>
      (filter === "all" || filter === state(c.id)) &&
      [c.id, c.question, c.type]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase().trim()),
  );
  const current = shown.find((c) => c.id === id) ?? shown[0];
  const done = count("approved") + count("correction");
  useEffect(() => {
    if (!dirty) return;
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  function canLeave() {
    return (
      !dirty ||
      window.confirm("Leave without exporting? Your changes will be lost.")
    );
  }
  function reset() {
    setFilter("all");
    setSearch("");
    setError("");
    setNotice("");
  }
  async function open(f: File, restoreNotes = false) {
    if (!canLeave()) return;
    try {
      if (f.size > 2000000) throw Error();
      const bytes = await f.arrayBuffer();
      const raw = new TextDecoder().decode(bytes);
      if (restoreNotes && pack) {
        const next = restore(raw, pack);
        setNotes(next);
        setId(
          cases.find((c) => !next[c.id] || next[c.id].status === "pending")
            ?.id ?? cases[0].id,
        );
      } else {
        const hash = Array.from(
          new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
          (n) => n.toString(16).padStart(2, "0"),
        ).join("");
        if (
          ![...Object.values(manifest), ...Object.values(expansion)].includes(
            hash,
          )
        )
          throw Error();
        const fresh: Pack = JSON.parse(raw);
        if (packDigest(fresh) !== hash) throw Error();
        setPack(fresh);
        setNotes({});
        setId(fresh.cases[0].id);
      }
      reset();
      setDirty(false);
      setNotice(restoreNotes ? "Decisions restored." : "Review file verified.");
    } catch {
      setError(
        restoreNotes
          ? "Use a decision export from this exact review file."
          : "Choose an original baseline or expansion review file. Modified or unrelated files cannot be opened.",
      );
    }
  }
  function decide(status: Status) {
    const comment = notes[current.id]?.comment ?? "";
    if (status === "correction" && !comment.trim()) {
      setError("Add a comment explaining what needs correction.");
      return;
    }
    setNotes({ ...notes, [current.id]: { comment, status } });
    setDirty(true);
    setError("");
    setNotice(current.id + " · " + labels[status]);
    if (status !== "pending") {
      const i = shown.indexOf(current);
      const next = [...shown.slice(i + 1), ...shown.slice(0, i)].find(
        (c) => state(c.id) === "pending",
      );
      if (next) setId(next.id);
    }
  }
  function download() {
    if (!pack) return;
    const decisions = cases
      .filter((c) => notes[c.id])
      .map((c) => ({ id: c.id, ...notes[c.id] }));
    const blob = new Blob(
      [
        JSON.stringify(
          {
            version: 1,
            split: pack.split,
            digest: packDigest(pack),
            decisions,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    );
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download =
      (pack.batch ? "decisions-expansion-" : "decisions-") +
      pack.split +
      ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    setDirty(false);
    setNotice("Export requested. Check your downloads before closing.");
  }
  return (
    <>
      <header>
        <div className={"nav " + s.nav}>
          <a href="/evaluations">
            <ArrowLeft size={17} />
            Evaluations
          </a>
          <span>
            <LockKeyhole size={15} />
            Private file · This tab only
          </span>
        </div>
      </header>
      <main className={s.main}>
        <input
          hidden
          type="file"
          ref={file}
          accept=".json"
          onChange={(ev) => {
            const f = ev.target.files?.[0];
            ev.target.value = "";
            if (f) void open(f);
          }}
        />
        <input
          hidden
          type="file"
          ref={resume}
          accept=".json"
          onChange={(ev) => {
            const f = ev.target.files?.[0];
            ev.target.value = "";
            if (f) void open(f, true);
          }}
        />
        <div className={s.head}>
          <div>
            <h1>Review Queue</h1>
            <p>
              {pack
                ? (pack.split === "dev" ? "Development" : "Held-out test") +
                  " · " +
                  pack.snapshot
                : "Review a private copy of the benchmark references."}
            </p>
          </div>
          {pack && (
            <div className={s.tools}>
              <button onClick={() => file.current?.click()}>Switch file</button>
              <button onClick={() => resume.current?.click()}>
                <Upload />
                Restore
              </button>
              <button className={s.primary} onClick={download}>
                <Download />
                Export decisions
              </button>
            </div>
          )}
        </div>
        {error && !error.startsWith("Add a comment") && (
          <p role="alert" className={s.error}>
            {error}
          </p>
        )}
        {!pack ? (
          <section className={s.start}>
            <span>
              <ClipboardCheck size={36} />
            </span>
            <h2>Open a private review file</h2>
            <p>
              All 200 references are approved. Restore your decisions to view them. Check each
              question against its reference result and SQL, or review the
              expected response for questions that need no query.
            </p>
            <button className={s.primary} onClick={() => file.current?.click()}>
              <Upload />
              Open review file
            </button>
            <aside>
              <b>Returning to a review?</b> Open the same file, then choose
              Restore and select your saved decisions. Nothing is uploaded.
              Export your work before leaving.
            </aside>
          </section>
        ) : (
          <>
            <div className={s.progress}>
              <div>
                <b>
                  {done} of {cases.length} reviewed
                </b>
                <span>
                  {count("approved")} approved · {count("correction")} need
                  correction · {count("skipped")} skipped
                </span>
              </div>
              <progress value={done} max={cases.length} />
              <div role="status">
                <span>{notice}</span>
                <b>{dirty ? "Export before leaving" : "Local review"}</b>
              </div>
            </div>
            {pack.split === "test" && (
              <p className={s.warn}>
                Held-out cases are for independent review. Keep them out of
                prompt development.
              </p>
            )}
            <div className={s.grid}>
              <section className={s.list}>
                <div className={s.filters}>
                  <label>
                    <Search size={16} />
                    <input
                      spellCheck={false}
                      aria-label="Find case"
                      placeholder="Search questions or IDs"
                      value={search}
                      onChange={(ev) => setSearch(ev.target.value)}
                    />
                  </label>
                  <select
                    aria-label="Review status"
                    value={filter}
                    onChange={(ev) => setFilter(ev.target.value)}
                  >
                    <option value="all">All cases ({cases.length})</option>
                    {Object.entries(labels).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v} ({count(k)})
                      </option>
                    ))}
                  </select>
                </div>
                <div className={s.scroll}>
                  {shown.map((c) => (
                    <button
                      key={c.id}
                      aria-pressed={current === c}
                      onClick={() => {
                        setId(c.id);
                        setError("");
                        if (innerWidth < 850) detail.current?.scrollIntoView();
                      }}
                    >
                      <span>
                        {c.id}
                        <b data-state={state(c.id)}>{labels[state(c.id)]}</b>
                      </span>
                      {c.question}
                    </button>
                  ))}
                </div>
              </section>
              <section ref={detail} className={s.detail}>
                {!current ? (
                  <>
                    <h2>No matching cases</h2>
                    <button onClick={reset}>Show all cases</button>
                  </>
                ) : (
                  <>
                    <div className={s.meta}>
                      {current.id} · {current.type.replaceAll("_", " ")} ·{" "}
                      {current.difficulty}
                      <b data-state={state(current.id)}>
                        {labels[state(current.id)]}
                      </b>
                    </div>
                    <h2>{current.question}</h2>
                    {current.gold_sql ? (
                      <>
                        <h3>Expected result</h3>
                        <div className={s.table}>
                          <table>
                            <thead>
                              <tr>
                                {Object.keys(current.expected[0]).map((k) => (
                                  <th key={k}>
                                    {k.replace(
                                      /^_col_(\d+)$/,
                                      (_, n) => "Value " + (Number(n) + 1),
                                    )}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {current.expected.map((r, i) => (
                                <tr key={i}>
                                  {Object.values(r).map((v, j) => (
                                    <td key={j}>{v ?? "NULL"}</td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        {current.local_differs && (
                          <p className={s.warn}>
                            The exploratory dataset differs here. The local
                            benchmark and Neon agree on this reference.
                          </p>
                        )}
                        <details>
                          <summary>Reference SQL</summary>
                          <pre>{current.gold_sql}</pre>
                        </details>
                        <details>
                          <summary>Business definitions</summary>
                          {Object.entries(pack.rules).map(([k, v]) => (
                            <p key={k}>
                              <b>{k.replaceAll("_", " ")}</b> · {v}
                            </p>
                          ))}
                        </details>
                        <p>
                          Verify the metric, date range, filters and grouping.{" "}
                          {current.order_matters
                            ? "Row order matters."
                            : "Row order is ignored."}
                        </p>
                      </>
                    ) : (
                      <>
                        <h3>Expected response</h3>
                        <p>
                          {current.guidance} {expected[current.type]} No SQL
                          should run.
                        </p>
                      </>
                    )}
                    <label className={s.comment}>
                      Reviewer comment
                      <textarea
                        spellCheck={false}
                        maxLength={1500}
                        value={notes[current.id]?.comment ?? ""}
                        placeholder="Explain any correction or uncertainty…"
                        onChange={(ev) => {
                          setId(current.id);
                          if (filter !== "pending") setFilter("all");
                          setDirty(true);
                          setError("");
                          setNotice("");
                          setNotes({
                            ...notes,
                            [current.id]: {
                              status: "pending",
                              comment: ev.target.value,
                            },
                          });
                        }}
                      />
                    </label>
                    {error.startsWith("Add a comment") && (
                      <p role="alert" className={s.error}>
                        {error}
                      </p>
                    )}
                    <div className={s.actions}>
                      <button
                        className={s.approve}
                        onClick={() => decide("approved")}
                      >
                        <Check />
                        Approve
                      </button>
                      <button
                        className={s.correct}
                        onClick={() => decide("correction")}
                      >
                        <Flag />
                        Request correction
                      </button>
                      <button onClick={() => decide("skipped")}>
                        <SkipForward />
                        Skip
                      </button>
                      {state(current.id) !== "pending" && (
                        <button onClick={() => decide("pending")}>
                          Reopen
                        </button>
                      )}
                    </div>
                    <p>
                      Editing a comment reopens the case. Decisions stay in this
                      tab until exported. The official benchmark stays
                      unchanged.
                    </p>
                  </>
                )}
              </section>
            </div>
          </>
        )}
      </main>
    </>
  );
}
