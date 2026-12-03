import { Pool } from "pg";
let pool: Pool | undefined;
export function database() {
  if (!process.env.AUTH_DATABASE_URL)
    throw new Error("Account storage is not configured.");
  pool ??= new Pool({
    connectionString: process.env.AUTH_DATABASE_URL,
    max: 5,
    connectionTimeoutMillis: 5000,
    idleTimeoutMillis: 10000,
    options:
      "-c search_path=nyaya_web,public -c statement_timeout=10000 -c timezone=UTC",
  });
  return pool;
}
export async function closeDatabase() {
  await pool?.end();
  pool = undefined;
}
