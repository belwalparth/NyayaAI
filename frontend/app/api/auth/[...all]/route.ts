import { toNextJsHandler } from "better-auth/next-js";
import { getAuth } from "@/lib/auth";
import { error } from "@/lib/http";
async function handle(request: Request) {
  const auth = getAuth();
  if (!auth) return error("Google sign-in is not configured yet.", 503);
  try {
    const handlers = toNextJsHandler(auth);
    return request.method === "GET"
      ? await handlers.GET(request)
      : await handlers.POST(request);
  } catch {
    return error("Sign-in could not be completed. Please try again.", 503);
  }
}
export const GET = handle;
export const POST = handle;
