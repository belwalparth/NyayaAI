import { sessionUser } from "@/lib/auth";
import { answerSchema, chatRequestSchema } from "@/lib/contracts";
import { sessionContext } from "@/lib/context";
import { HistoryStore } from "@/lib/history";
import { boundedJSON, error, json, sameOrigin } from "@/lib/http";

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
    let userId: string | null = null;
    let messages = input.history;
    if (input.saveHistory) {
      const user = await sessionUser(request.headers);
      if (!user) return error("Sign in with Google before saving a chat.", 401);
      store = new HistoryStore();
      userId = user.id;
      // Ignore caller-supplied history for stored chats. Identity comes only from the session.
      messages = await store.checkCapacity(
        userId,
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
    const base = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
    const response = await fetch(new URL("/api/questions", base), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: input.question,
        topic: input.topic,
        history: context.history,
      }),
      signal: AbortSignal.timeout(95000),
      cache: "no-store",
    });
    if (!response.ok) {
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
