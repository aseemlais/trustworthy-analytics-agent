import { cookies } from "next/headers";

// Only this opaque cookie may cross the boundary to the analytics API.
export async function browserHeaders(): Promise<Record<string, string>> {
  const value = (await cookies()).get("retail_browser")?.value;
  return value && /^[A-Za-z0-9_-]{43}$/.test(value)
    ? { Cookie: `retail_browser=${value}` }
    : {};
}
