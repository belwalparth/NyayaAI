import { z } from "zod";
import { sessionUser } from "@/lib/auth";
import { HistoryStore } from "@/lib/history";
import { error, json, sameOrigin } from "@/lib/http";

export async function GET(request: Request) {
  try {
    const user = await sessionUser(request.headers);
    if (!user) return error("Sign in to see saved chats.", 401);
    const id = new URL(request.url).searchParams.get("id");
    const store = new HistoryStore();
    if (!id) return json({ conversations: await store.list(user.id) });
    if (!z.uuid().safeParse(id).success) return error("Chat unavailable.", 404);
    const messages = await store.load(user.id, id);
    return messages
      ? json({ messages })
      : error("That chat has expired or is unavailable.", 404);
  } catch {
    return error("Saved chats are unavailable.", 503);
  }
}
export async function DELETE(request: Request) {
  if (!sameOrigin(request))
    return error("This request must come from the app.", 403);
  try {
    const user = await sessionUser(request.headers);
    if (!user) return error("Sign in to delete saved chats.", 401);
    const id = new URL(request.url).searchParams.get("id");
    if (id && !z.uuid().safeParse(id).success)
      return error("Chat unavailable.", 404);
    await new HistoryStore().delete(user.id, id);
    return json({ deleted: true });
  } catch {
    return error("Saved chats could not be deleted.", 503);
  }
}
