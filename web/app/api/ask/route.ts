import { browserHeaders } from "../browser";
import examples from "../../examples.json";

export const maxDuration = 60;

// A sleeping host can return an HTML wake-up page even with a 200 response.
export async function GET() {
  const base = process.env.RETAIL_API_URL;
  const headers = { "Cache-Control": "no-store" };
  if (!base) return Response.json({ ready: true }, { headers });
  try {
    const response = await fetch(new URL("/health", base), {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(12000),
    });
    if (response.ok && (await response.json()).status === "ok")
      return Response.json({ ready: true }, { headers });
  } catch {
    // The browser retries only this read-only request.
  }
  return Response.json({ ready: false }, { headers, status: 503 });
}

export async function POST(request: Request) {
  const body = await request.json().catch(() => null);
  const question = body?.question;
  if (typeof question !== "string" || !question.trim() || question.length > 500)
    return Response.json(
      { message: "Enter a question of up to 500 characters." },
      { status: 400 },
    );
  const base = process.env.RETAIL_API_URL;
  if (!base) {
    const sample = examples.find(
      (e) => e.question.toLowerCase() === question.trim().toLowerCase(),
    );
    return sample
      ? Response.json({ ...sample, sample: true })
      : Response.json(
          {
            message:
              "Preview mode. Choose an example below to explore the dataset. Custom questions require the connected API.",
          },
          { status: 503 },
        );
  }
  try {
    const response = await fetch(new URL("/ask", base), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(await browserHeaders()),
      },
      body: JSON.stringify({ question }),
      signal: AbortSignal.timeout(55000),
    });
    if (response.status === 429)
      return Response.json(
        { message: "Request limit reached. Try again in a minute." },
        { status: 429 },
      );
    if (!response.ok) {
      console.warn("Ask upstream status", response.status);
      return Response.json(
        {
          message:
            "The analytics service could not process your question. Please try again.",
        },
        { status: 502 },
      );
    }
    const result = Response.json(await response.json(), {
      headers: {
        "Cache-Control": "private, no-store",
        "X-Run-Storage": response.headers.get("X-Run-Storage") ?? "memory",
      },
    });
    const cookie = response.headers.get("set-cookie");
    if (cookie?.startsWith("retail_browser="))
      result.headers.set("Set-Cookie", cookie);
    return result;
  } catch (error) {
    console.warn(
      "Ask request failed",
      error instanceof Error ? error.name : "unknown",
    );
    return Response.json(
      {
        message:
          "The connection was interrupted. Check your Control Room before trying again.",
      },
      { status: 503 },
    );
  }
}
