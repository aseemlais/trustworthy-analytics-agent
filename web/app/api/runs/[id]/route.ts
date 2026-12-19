import { browserHeaders } from "../../browser";

export async function GET(
  _: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  const base = process.env.RETAIL_API_URL;
  const headers = await browserHeaders();
  if (!base || !headers.Cookie || !/^[a-f0-9-]{36}$/.test(id))
    return new Response(null, { status: 404 });
  try {
    const res = await fetch(new URL(`/runs/${id}`, base), {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (res.ok)
      return Response.json(await res.json(), {
        headers: { "Cache-Control": "private, no-store" },
      });
    return new Response(null, { status: res.status });
  } catch {
    return new Response(null, { status: 503 });
  }
}
