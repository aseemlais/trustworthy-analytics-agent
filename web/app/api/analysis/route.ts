export const maxDuration = 60;
export async function POST(request: Request) {
  return forward(await request.json().catch(() => null));
}
async function forward(body: { mode: string; question: string } | null) {
  const headers = { "Cache-Control": "private, no-store" };
  const fail = (status: number) =>
    Response.json({ error: true }, { status, headers });
  const base = process.env.RETAIL_API_URL;
  if (!base) return fail(503);

  if (
    !body ||
    !["investigate", "counts", "regional"].includes(body.mode) ||
    typeof body.question !== "string" ||
    body.question.length > 500
  )
    return fail(422);
  try {
    const res = await fetch(new URL("/analysis", base), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: body.mode, question: body.question }),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(51000),
    });
    if (!res.ok)
      return fail([422, 429].includes(res.status) ? res.status : 503);
    const result = await res.json();
    if (result.mode !== body.mode || !result.trace?.steps) return fail(503);
    return Response.json(result, { headers });
  } catch {
    return fail(503);
  }
}

// This read-only view always runs the fixed synthetic investigation. No model call.
export function GET() {
  return forward({ mode: "investigate", question: "" });
}
