import { getEncoding } from "js-tiktoken";
import type { Message } from "./contracts";

let encoding: ReturnType<typeof getEncoding> | undefined;
function tokens(messages: Message[]) {
  encoding ??= getEncoding("cl100k_base");
  return encoding.encode(JSON.stringify(messages)).length;
}

export function sessionContext(messages: Message[]): {
  history: Message[];
  omitted: boolean;
} {
  if (
    messages.length % 2 ||
    messages.some((m, i) => m.role !== (i % 2 ? "assistant" : "user"))
  ) {
    throw new Error("Start a new question; this conversation is incomplete.");
  }
  if (!messages.length) return { history: [], omitted: false };
  // Preserve the first question and recent user facts. Never summarize using another model.
  const first = messages.slice(0, 2);
  if (tokens(first) > 1800)
    throw new Error(
      "Please start a new question and restate the important facts.",
    );
  let chosen = first;
  let omitted = false;
  for (let i = messages.length - 2; i >= 2; i -= 2) {
    const candidate = [...first, ...messages.slice(i)];
    if (candidate.length > 10 || tokens(candidate) > 1800) {
      omitted = true;
      break;
    }
    chosen = candidate;
  }
  return { history: chosen, omitted };
}
