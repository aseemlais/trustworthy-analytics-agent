"use client";
import { useState } from "react";
import { ThumbsUp, ThumbsDown, Check } from "lucide-react";
import "./feedback.css";

const issues = {
  numbers: "Incorrect numbers",
  intent: "Misunderstood question",
  metric: "Wrong metric or calculation",
  incomplete: "Incomplete analysis",
  refusal: "Incorrect refusal or clarification",
  other: "Other",
};
const submitted = new Set<string>();

export default function Feedback({ id }: { id: string }) {
  const [negative, expand] = useState(false),
    [busy, setBusy] = useState(false),
    [done, finish] = useState(submitted.has(id)),
    [error, warn] = useState("");
  async function send(helpful: boolean, data?: FormData) {
    if (busy) return;
    setBusy(true);
    warn("");
    try {
      const res = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          run_id: id,
          helpful,
          category: data?.get("category"),
          comment: data?.get("comment"),
        }),
      });
      if (res.ok && (await res.json()).saved === true) {
        submitted.add(id);
        finish(true);
      } else
        warn(
          res.status === 422
            ? "Remove links, sensitive details or long identifiers and retry."
            : res.status === 404
              ? "This answer was already rated or is no longer available."
              : res.status === 429
                ? "Please wait a minute before retrying."
                : "Couldn’t confirm submission. Please try again.",
        );
    } catch {
      warn("Couldn’t confirm submission. Please try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="feedback29">
      {done ? (
        <span role="status">
          <Check size={17} />
          Thank you. Your feedback was saved for review.
        </span>
      ) : (
        <>
          <div>
            Was this answer helpful?
            <button disabled={busy} onClick={() => send(true)}>
              <ThumbsUp size={16} />
              Yes
            </button>
            <button
              disabled={busy}
              aria-expanded={negative}
              onClick={() => {
                expand(!negative);
                warn("");
              }}
            >
              <ThumbsDown size={16} />
              No
            </button>
          </div>
          {negative && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send(false, new FormData(e.currentTarget));
              }}
            >
              <label>
                What went wrong?
                <select required name="category" defaultValue="">
                  <option disabled value="">
                    Choose a reason
                  </option>
                  {Object.entries(issues).map(([code, name]) => (
                    <option key={code} value={code}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                What did you expect? (optional)
                <textarea
                  name="comment"
                  rows={2}
                  maxLength={400}
                  placeholder="Leave out personal details and secrets."
                />
              </label>
              <small>
                The project owner can review feedback with this run for up to 30
                days.
              </small>
              <button disabled={busy} type="submit">
                {busy ? "Sending…" : "Send feedback"}
              </button>
            </form>
          )}
          {error && <p role="alert">{error}</p>}
        </>
      )}
    </div>
  );
}
