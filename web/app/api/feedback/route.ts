import { browserHeaders } from "../browser";
export async function POST(request: Request) {
  const base = process.env.RETAIL_API_URL;
  const headers = { "Cache-Control": "private, no-store" };
  const fail = (status: number) =>
    Response.json({ saved: false }, { headers, status });
  if (!base) return fail(503);
  if (
    request.headers.get("content-type")?.split(";")[0] !== "application/json" ||
    request.headers.get("sec-fetch-site") === "cross-site"
  )
    return fail(403);
  const cookie = await browserHeaders();
  if (!cookie.Cookie) return fail(404);
  const body = await request.json().catch(() => null);
  if (!body || JSON.stringify(body).length > 4096) return fail(422);
  try {
    const response = await fetch(new URL("/feedback", base), {
      method: "POST",
      headers: { "Content-Type": "application/json", ...cookie },
      body: JSON.stringify(body),
      redirect: "error",
      signal: AbortSignal.timeout(12000),
    });
    if (!response.ok)
      return fail(
        [404, 422, 429].includes(response.status) ? response.status : 503,
      );
    if ((await response.json()).saved === true)
      return Response.json({ saved: true }, { headers });
  } catch {}
  return fail(503);
}
