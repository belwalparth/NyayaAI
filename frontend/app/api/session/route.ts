import { googleConfigured, sessionUser } from "@/lib/auth";
import { json } from "@/lib/http";
import { reportAuthFailure } from "@/lib/auth-diagnostics";
export async function GET(request: Request) {
  try {
    const user = await sessionUser(request.headers);
    return json({
      configured: googleConfigured(),
      user: user ? { name: user.name } : null,
    });
  } catch (cause) {
    reportAuthFailure("session", cause);
    return json({
      configured: googleConfigured(),
      user: null,
      unavailable: true,
    });
  }
}
