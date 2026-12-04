import { createHmac } from "node:crypto";
import { isIP } from "node:net";
import type { Pool } from "pg";
import { database } from "./database";

export const QUESTION_LIMIT_SCHEMA = `
CREATE TABLE IF NOT EXISTS question_limits (
  subject text PRIMARY KEY CHECK(length(subject)=64),
  used integer NOT NULL CHECK(used BETWEEN 1 AND 11),
  reset_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS question_limits_expiry ON question_limits(reset_at);
`;

export function questionSubject(headers: Headers, userId: string | null) {
  const secret = process.env.BETTER_AUTH_SECRET;
  if (!secret) throw new Error("Question limits are not configured.");
  let identity: string;
  if (userId) {
    identity = `user:${userId}`;
  } else if (process.env.VERCEL === "1") {
    // Trust only Vercel's edge-set header when running on that platform.
    // https://vercel.com/docs/headers/request-headers#x-vercel-forwarded-for
    const ip = headers.get("x-vercel-forwarded-for")?.trim() ?? "";
    if (!isIP(ip)) throw new Error("Trusted guest address is unavailable.");
    const canonical = isIP(ip) === 6 ? new URL(`http://[${ip}]/`).hostname : ip;
    identity = `guest:${canonical}`;
  } else if (process.env.NODE_ENV !== "production") {
    // Local Next.js Request has no peer address. Never trust arbitrary XFF here.
    identity = "guest:local-development";
  } else {
    throw new Error("A verified deployment IP source is required for guests.");
  }
  return createHmac("sha256", secret).update(identity).digest("hex");
}

export class QuestionLimiter {
  constructor(private pool?: Pool) {}

  async admit(subject: string): Promise<{ allowed: boolean; retryAfter: number }> {
    if (!/^[a-f0-9]{64}$/.test(subject)) throw new Error("Invalid quota subject.");
    const { rows } = await (this.pool ?? database()).query(
      `INSERT INTO question_limits(subject,used,reset_at)
       VALUES($1,1,now()+interval '30 minutes')
       ON CONFLICT(subject) DO UPDATE SET
         used=CASE WHEN question_limits.reset_at<=now() THEN 1
                   ELSE LEAST(question_limits.used+1,11) END,
         reset_at=CASE WHEN question_limits.reset_at<=now() THEN now()+interval '30 minutes'
                       ELSE question_limits.reset_at END
       RETURNING used<=10 AS allowed,
         GREATEST(1,CEIL(EXTRACT(EPOCH FROM reset_at-now())))::int AS retry_after`,
      [subject],
    );
    return { allowed: rows[0].allowed, retryAfter: rows[0].retry_after };
  }

  async cleanup() {
    return (await (this.pool ?? database()).query(
      "DELETE FROM question_limits WHERE reset_at<=now()",
    )).rowCount;
  }
}
