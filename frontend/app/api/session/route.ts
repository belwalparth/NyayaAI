import { googleConfigured, sessionUser } from "@/lib/auth";
import { json } from "@/lib/http";
export async function GET(request: Request) {
  try {
    const user = await sessionUser(request.headers);
    return json({
      configured: googleConfigured(),
      user: user ? { name: user.name } : null,
    });
  } catch {
    return json({
      configured: googleConfigured(),
      user: null,
      unavailable: true,
    });
  }
}
