import { browserHeaders } from "../browser";
import examples from "../../examples.json";

export const maxDuration = 60;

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
      headers: { "Content-Type": "application/json", ...(await browserHeaders()) },
      body: JSON.stringify({ question }),
      signal: AbortSignal.timeout(55000),
    });
    if (response.status === 429)
      return Response.json(
        { message: "Request limit reached. Try again in a minute." },
        { status: 429 },
      );
    if (!response.ok) throw Error();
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
  } catch {
    return Response.json(
      {
        message:
          "The analytics service didn't respond. It may be waking up. Try again shortly.",
      },
      { status: 503 },
    );
  }
}
