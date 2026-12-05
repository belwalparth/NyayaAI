import { toNextJsHandler } from "better-auth/next-js";
import { getAuth } from "@/lib/auth";
import { error } from "@/lib/http";
import { reportAuthFailure } from "@/lib/auth-diagnostics";
async function handle(request: Request) {
  try {
    const auth = getAuth();
    if (!auth) return error("Google sign-in is not configured yet.", 503);
    const handlers = toNextJsHandler(auth);
    return request.method === "GET"
      ? await handlers.GET(request)
      : await handlers.POST(request);
  } catch (cause) {
    reportAuthFailure("handler", cause);
    return error("Sign-in could not be completed. Please try again.", 503);
  }
}
export const GET = handle;
export const POST = handle;
