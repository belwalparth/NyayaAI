import { sessionUser } from "@/lib/auth";
import { answerSchema, chatRequestSchema } from "@/lib/contracts";
import { sessionContext } from "@/lib/context";
import { HistoryStore } from "@/lib/history";
import { boundedJSON, error, json, sameOrigin } from "@/lib/http";
import { QuestionLimiter, questionSubject } from "@/lib/question-limit";

export const runtime = "nodejs";
export async function POST(request: Request) {
  if (!sameOrigin(request))
    return error("This request must come from the app.", 403);
  let input;
  try {
    input = chatRequestSchema.parse(await boundedJSON(request));
  } catch {
    return error(
      "Use a question of up to 2,000 characters and a bounded active chat.",
      422,
    );
  }
  try {
    let store: HistoryStore | null = null;
    const user = await sessionUser(request.headers);
    const userId = user?.id ?? null;
    let messages = input.history;
    if (input.saveHistory) {
      if (!user) return error("Sign in with Google before saving a chat.", 401);
      store = new HistoryStore();
      // Ignore caller-supplied history for stored chats. Identity comes only from the session.
      messages = await store.checkCapacity(
        user.id,
        input.conversationId,
        input.topic,
      );
    } else if (input.conversationId) {
      return error(
        "Start a new temporary chat or enable saving to resume this conversation.",
        422,
      );
    }
    let context;
    try {
      context = sessionContext(messages);
    } catch {
      return error(
        "Earlier context is too long. Start a new question and restate the important facts.",
        422,
      );
    }
    const proxySecret = process.env.API_PROXY_SECRET;
    if (process.env.NODE_ENV === "production" && !proxySecret)
      throw new Error("The backend proxy is not configured.");
    const quota = await new QuestionLimiter().admit(questionSubject(request.headers, userId));
    if (!quota.allowed) {
      const limited = error(
        `You have reached the limit of 10 questions per 30 minutes. Try again in about ${Math.ceil(quota.retryAfter / 60)} minutes.`,
        429,
      );
      limited.headers.set("Retry-After", String(quota.retryAfter));
      return limited;
    }
    const base = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
    const response = await fetch(new URL("/api/questions", base), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(proxySecret ? { "x-nyaya-proxy-key": proxySecret } : {}),
      },
      body: JSON.stringify({
        question: input.question,
        topic: input.topic,
        history: context.history,
      }),
      signal: AbortSignal.timeout(95000),
      cache: "no-store",
    });
    if (!response.ok) {
      // Only known service codes: never log backend bodies, questions or credentials.
      let backendCode = "unknown";
      try {
        const failure = await response.json();
        const code = failure?.error?.code;
        if (["proxy_required", "not_configured", "sources_unavailable", "answer_unavailable",
          "busy", "rate_limited", "answer_timeout", "topic_unavailable", "unavailable"].includes(code))
          backendCode = code;
      } catch { /* A platform failure may not return JSON. */ }
      console.error("answer_backend_failure", JSON.stringify({status:response.status, code:backendCode}));
      return error(
        response.status === 429
          ? "Please wait a minute before asking another question."
          : response.status === 504
            ? "The answer timed out. Nothing was retried automatically."
            : "The assistant could not provide a cited answer. Please try again shortly.",
        response.status,
      );
    }
    const result = answerSchema.parse(await response.json());
    let conversationId: string | null = null;
    let saveError = false;
    if (store && userId) {
      try {
        conversationId = await store.save(
          userId,
          input.conversationId,
          input.question,
          result,
          input.topic,
        );
      } catch {
        saveError = true;
      }
    }
    return json({
      result,
      conversationId,
      contextOmitted: context.omitted,
      saveError,
    });
  } catch {
    return error(
      "The assistant or account storage is unavailable. No automatic retry was made.",
      503,
    );
  }
}
