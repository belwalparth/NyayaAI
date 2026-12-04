import { topicCatalogSchema } from "@/lib/contracts";
import { error, json } from "@/lib/http";

export async function GET() {
  try {
    const base = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
    const response = await fetch(new URL("/api/coverage", base), {
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) return error("Topic availability is unavailable.", 503);
    return json(topicCatalogSchema.parse(await response.json()));
  } catch {
    return error("Topic availability is unavailable.", 503);
  }
}
