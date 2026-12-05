// Read-only deployment diagnostic. Prints schema readiness and public row counts only.
import { Pool } from "pg";
const url = process.argv.includes("--auth-database") ? process.env.AUTH_DATABASE_URL : process.env.DATABASE_URL;
if (!url) throw new Error("Corpus database URL is absent.");
const pool = new Pool({connectionString:url,connectionTimeoutMillis:10000});
try {
  const tables = await pool.query(`SELECT
    to_regclass('nyaya.documents') IS NOT NULL AS documents,
    to_regclass('nyaya.sections') IS NOT NULL AS sections,
    to_regclass('nyaya.chunks') IS NOT NULL AS chunks,
    to_regclass('nyaya.embeddings') IS NOT NULL AS embeddings,
    EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector') AS vector`);
  console.log("corpus_readiness", JSON.stringify(tables.rows[0]));
  if (Object.values(tables.rows[0]).every(Boolean)) {
    const counts = await pool.query(`SELECT
      (SELECT count(*)::int FROM nyaya.documents) AS documents,
      (SELECT count(*)::int FROM nyaya.sections) AS sections,
      (SELECT count(*)::int FROM nyaya.chunks) AS chunks,
      (SELECT count(*)::int FROM nyaya.embeddings) AS embeddings`);
    console.log("corpus_counts", JSON.stringify(counts.rows[0]));
  }
} catch (cause) {
  const code = (cause as {code?:string}).code;
  console.error("corpus_check_failed", typeof code === "string" && /^[0-9A-Z_]{2,30}$/.test(code) ? code : "unknown");
  process.exitCode = 1;
} finally { await pool.end(); }
