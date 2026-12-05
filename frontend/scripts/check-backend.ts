export {};
const base = process.env.BACKEND_URL;
const secret = process.env.API_PROXY_SECRET;
if (!base || !secret) throw new Error("Backend operator configuration is absent.");
const response = await fetch(new URL("/api/readiness", base), {
  headers: {"x-nyaya-proxy-key":secret}, signal:AbortSignal.timeout(25000),
});
const data = await response.json();
const codes = ["ready", "database_not_configured", "vector_missing", "corpus_tables_missing", "corpus_not_ready", "database_unreachable"];
console.log("backend_readiness", JSON.stringify({status:response.status,
  code:codes.includes(data.code) ? data.code : "unknown",ready:data.ready === true}));
