import { getMigrations } from "better-auth/db/migration";
import { createAuth } from "../lib/auth";
import { database, closeDatabase } from "../lib/database";
import { HISTORY_SCHEMA } from "../lib/history";
import { QUESTION_LIMIT_SCHEMA } from "../lib/question-limit";

try {
  if (!process.env.BETTER_AUTH_SECRET || !process.env.BETTER_AUTH_URL)
    throw new Error("Missing auth configuration.");
  await database().query("CREATE SCHEMA IF NOT EXISTS nyaya_web");
  const { runMigrations } = await getMigrations(createAuth().options);
  await runMigrations();
  await database().query(HISTORY_SCHEMA);
  await database().query(QUESTION_LIMIT_SCHEMA);
  console.log(
    "Authentication, seven-day history and question limits are ready; legal corpus tables were not changed.",
  );
} catch {
  console.error(
    "Account migration failed. Check database access and auth environment configuration.",
  );
  process.exitCode = 1;
} finally {
  await closeDatabase();
}
