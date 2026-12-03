import { betterAuth } from "better-auth";
import { nextCookies } from "better-auth/next-js";
import { database } from "./database";

export function googleConfigured() {
  return Boolean(
    process.env.AUTH_DATABASE_URL &&
    process.env.BETTER_AUTH_SECRET &&
    process.env.BETTER_AUTH_URL &&
    process.env.GOOGLE_CLIENT_ID &&
    process.env.GOOGLE_CLIENT_SECRET,
  );
}
export function createAuth() {
  return betterAuth({
    database: database(),
    baseURL: process.env.BETTER_AUTH_URL,
    secret: process.env.BETTER_AUTH_SECRET,
    socialProviders: googleConfigured()
      ? {
          google: {
            clientId: process.env.GOOGLE_CLIENT_ID!,
            clientSecret: process.env.GOOGLE_CLIENT_SECRET!,
            scope: ["openid", "email", "profile"],
          },
        }
      : {},
    session: { expiresIn: 60 * 60 * 24 * 7, updateAge: 60 * 60 * 24 },
    account: { encryptOAuthTokens: true, accountLinking: { enabled: false } },
    logger: { disabled: true },
    plugins: [nextCookies()],
  });
}
let instance: ReturnType<typeof createAuth> | undefined;
export function getAuth() {
  if (!googleConfigured()) return null;
  return (instance ??= createAuth());
}
export async function sessionUser(headers: Headers) {
  const auth = getAuth();
  if (!auth) return null;
  const session = await auth.api.getSession({ headers });
  return session?.user ?? null;
}
