// Never log messages, stacks, URLs, cookies, tokens or provider response bodies.
export function reportAuthFailure(stage: "session" | "handler", cause: unknown) {
  const codes: string[] = [];
  const categories = new Set<string>();
  let current = cause;
  for (let depth = 0; depth < 5 && current instanceof Error; depth++) {
    const code = (current as Error & { code?: unknown }).code;
    if (typeof code === "string" && /^(?:[A-Z0-9_]{2,40})$/.test(code)) codes.push(code);
    const message = current.message.toLowerCase();
    for (const [pattern, category] of [
      [/url|baseurl/, "url_configuration"],
      [/connect|timeout|enotfound/, "database_connection"],
      [/relation .* does not exist|schema/, "database_schema"],
      [/secret|encrypt/, "secret_configuration"],
      [/ssl|certificate/, "database_tls"],
      [/adapter|database type/, "database_adapter"],
    ] as const) if (pattern.test(message)) categories.add(category);
    current = current.cause;
  }
  const base = process.env.BETTER_AUTH_URL ?? "";
  let validBaseURL = false;
  try { validBaseURL = new URL(base).protocol === "https:"; } catch { /* invalid configuration */ }
  console.error("auth_failure", JSON.stringify({stage, codes, categories: [...categories],
    validBaseURL, baseURLHasWhitespace: base !== base.trim(),
    databaseURLIsPostgres: /^postgres(?:ql)?:\/\//.test(process.env.AUTH_DATABASE_URL ?? ""),
    secretLongEnough: (process.env.BETTER_AUTH_SECRET?.length ?? 0) >= 32,
  }));
}
