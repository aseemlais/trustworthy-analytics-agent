import { browserHeaders } from "../browser";

export const maxDuration = 60;

export async function GET() {
  const headers = await browserHeaders();
  const options = {
    headers: { "Cache-Control": "private, no-store", Vary: "Cookie" },
  };
  if (!headers.Cookie) return Response.json([], options);
  const base = process.env.RETAIL_API_URL;
  if (base) {
    try {
      const res = await fetch(new URL("/control-room", base), {
        headers,
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(55000),
      });
      if (res.ok) return Response.json(await res.json(), options);
    } catch {
      // Keep backend errors private.
    }
  }
  return new Response(null, { ...options, status: 503 });
}
