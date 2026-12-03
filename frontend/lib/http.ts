export function json(data: unknown, status = 200) {
  return Response.json(data, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}
export function error(message: string, status = 400) {
  return json({ error: message }, status);
}
export function sameOrigin(request: Request) {
  try {
    const origin = request.headers.get("origin");
    if (!origin) return false;
    const url = new URL(request.url);
    const host = request.headers.get("host") ?? url.host;
    const expected = process.env.BETTER_AUTH_URL
      ? new URL(process.env.BETTER_AUTH_URL).origin
      : `${url.protocol}//${host}`;
    if (origin === expected) return true;
    const incoming = new URL(origin);
    return (
      process.env.NODE_ENV !== "production" &&
      incoming.protocol === "http:" &&
      ["localhost", "127.0.0.1"].includes(incoming.hostname) &&
      incoming.host === host
    );
  } catch {
    return false;
  }
}
export async function boundedJSON(request: Request) {
  if (request.headers.get("content-type")?.split(";")[0] !== "application/json")
    throw new Error("JSON required.");
  const reader = request.body?.getReader();
  if (!reader) throw new Error("JSON required.");
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > 32768) throw new Error("Request too large.");
      chunks.push(value);
    }
  } finally {
    await reader.cancel();
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}
