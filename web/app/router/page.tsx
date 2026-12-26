"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowLeft, Network, ArrowRight } from "lucide-react";
import { recent, type Entry } from "./history";

export default function RouterPage() {
  const [rows, setRows] = useState<Entry[]>([]);
  useEffect(() => {
    const refresh = () => setRows(recent());
    const frame = requestAnimationFrame(refresh);
    window.addEventListener("pageshow", refresh);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("pageshow", refresh);
    };
  }, []);
  return (
    <div className="routing">
      <Link href="/">
        <ArrowLeft size={16} /> Ask AI
      </Link>
      <h1>
        <Network size={29} /> Router
      </h1>
      <p>Follow each question from the first route to the final answer.</p>
      <section>
        {[
          ["Local", "Built-in metrics and safety checks"],
          ["Fast", "20B for simpler questions"],
          ["Strong", "120B for complex requests or eligible corrections"],
          ["Fallback", "Gemini for temporary Groq failures when configured"],
        ].map(([name, description]) => (
          <div key={name}>
            <strong>{name}</strong>
            {description}
          </div>
        ))}
      </section>
      <h2>Recent routes</h2>
      <p>
        Up to 20 requests from this tab. Only routing details are saved here.
      </p>
      {!rows.length && (
        <div className="route-empty">
          <b>No routes yet</b>
          <p>
            Ask a question to see the model, timing and tokens for every step.
          </p>
          <Link href="/">
            Ask a question <ArrowRight size={16} />
          </Link>
        </div>
      )}
      {rows.map((r) => (
        <section className="journey" key={r.time}>
          <time>{new Date(r.time).toLocaleTimeString()}</time>
          {r.steps.map((s) => (
            <div key={s.tier}>
              <strong>
                {s.tier} · {s.model || "Built-in"}
              </strong>
              {s.reason}
              <p>
                {s.status} · {s.ms} ms · {s.tokens} tokens
              </p>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
