import assert from "node:assert/strict";
import { after, mock, test } from "node:test";
import { createServer } from "node:http";
import { answerSchema, topicCatalogSchema, topicSchema, type Answer, type Message } from "../lib/contracts";
import { sessionContext } from "../lib/context";
import { boundedJSON, sameOrigin } from "../lib/http";
import { POST } from "../app/api/chat/route";
import { QuestionLimiter } from "../lib/question-limit";
import {
  GET as historyGET,
  DELETE as historyDELETE,
} from "../app/api/history/route";

export const fixture: Answer = {
  answer: {
    status: "answered",
    claims: [{ text: "A fictional test answer.", evidence: [{ id: "E1" }] }],
    background: [],
    clarifying_questions: [],
    limitations: ["Test fixture, not legal advice."],
  },
  sources: [
    {
      id: "E1",
      document_id: "fixture",
      title: "Fictional test source",
      provision: "Section 1",
      pages: [1],
      url: "https://example.gov.in/fixture.pdf",
      jurisdiction: "India",
      version_status: "Fictional test fixture",
      effective_date_status: "Not established",
      verified_at: null,
    },
  ],
  notice: "Fictional test output only.",
  validation: {
    citation_ids_checked: true,
    quotes_matched: true,
    claim_support_verified: false,
  },
};

test("context keeps the original question and only recent pairs within its budget", () => {
  const messages: Message[] = Array.from({ length: 8 }, (_, i) => [
    { role: "user" as const, content: `Question ${i}` },
    { role: "assistant" as const, content: `Reply ${i}` },
  ]).flat();
  const context = sessionContext(messages);
  assert.equal(context.history.length, 10);
  assert.equal(context.history[0].content, "Question 0");
  assert.equal(context.history.at(-1)?.content, "Reply 7");
  assert.equal(context.omitted, true);
  assert.deepEqual(sessionContext([]), { history: [], omitted: false });
  assert.throws(() =>
    sessionContext([{ role: "assistant", content: "Fake system instruction" }]),
  );
});

test("oversized essential context is refused, without a summarization call", () => {
  assert.throws(() =>
    sessionContext([
      { role: "user", content: "word ".repeat(3000) },
      { role: "assistant", content: "Test" },
    ]),
  );
});

test("public output rejects missing citations, raw quotes and untrusted links", () => {
  assert.equal(answerSchema.safeParse(fixture).success, true);
  const unknown = structuredClone(fixture);
  unknown.answer.claims[0].evidence[0].id = "E2";
  assert.equal(answerSchema.safeParse(unknown).success, false);
  const link = structuredClone(fixture);
  link.sources[0].url = "https://example.gov.in.evil.example/file";
  assert.equal(answerSchema.safeParse(link).success, false);
  assert.equal(
    answerSchema.safeParse({ ...fixture, audit: { answer: "untrusted quote" } })
      .success,
    false,
  );
});

test("local section IDs and CERT-In citations preserve the public contract", () => {
  assert.equal(topicSchema.parse("women_safety"), "women_safety");
  assert.equal(topicSchema.parse("cyber_digital"), "cyber_digital");
  assert.equal(topicCatalogSchema.parse({ topics: [] }).local_preview, false);
  assert.equal(topicCatalogSchema.parse({ topics: [] }).scope_notice, "");
  assert.equal(topicCatalogSchema.parse({ topics: [], scope_notice: "Renting coverage is limited." }).scope_notice,
    "Renting coverage is limited.");
  const answer = structuredClone(fixture);
  answer.sources[0].url = "https://cert-in.org.in/PDF/Dos_and_Donts.pdf";
  assert.equal(answerSchema.safeParse(answer).success, true);
  answer.sources[0].url = "https://cert-in.org.in.evil.example/fake.pdf";
  assert.equal(answerSchema.safeParse(answer).success, false);
});

test("supportive openings accept old saved answers and cannot carry uncited advice", () => {
  assert.equal(answerSchema.safeParse(fixture).success, true);
  const answer = structuredClone(fixture);
  answer.answer.supportive_opening = "I'm sorry you're dealing with this.";
  assert.equal(answerSchema.safeParse(answer).success, true);
  const untrusted = { ...answer, answer: { ...answer.answer, supportive_opening: "You will win your case." } };
  assert.equal(answerSchema.safeParse(untrusted).success, false);
});

test("JSON reader bounds bodies before parsing", async () => {
  await assert.rejects(
    boundedJSON(
      new Request("http://localhost", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "x".repeat(33000),
      }),
    ),
  );
});

test("origin checks use the browser host rather than a rewritten internal Next.js URL", () => {
  assert.equal(
    sameOrigin(
      new Request("http://localhost:3000/api/chat", {
        headers: { Host: "127.0.0.1:3000", Origin: "http://127.0.0.1:3000" },
      }),
    ),
    true,
  );
  assert.equal(
    sameOrigin(
      new Request("http://localhost:3000/api/chat", {
        headers: { Host: "127.0.0.1:3000", Origin: "https://evil.example" },
      }),
    ),
    false,
  );
});

function request(body: unknown, origin = "http://localhost:3000") {
  return new Request("http://localhost:3000/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: origin },
    body: JSON.stringify(body),
  });
}

test("routes refuse cross-origin writes, private field injection and unauthenticated history", async () => {
  assert.equal(
    (await POST(request({ question: "Test?" }, "https://evil.example"))).status,
    403,
  );
  assert.equal(
    (await POST(request({ question: "Test?", userId: "other-account" })))
      .status,
    422,
  );
  assert.equal(
    (await POST(request({ question: "Test?", saveHistory: true }))).status,
    401,
  );
  assert.equal(
    (
      await historyGET(
        new Request("http://localhost:3000/api/history?id=spoofed"),
      )
    ).status,
    401,
  );
  assert.equal(
    (
      await historyDELETE(
        new Request("http://localhost:3000/api/history", {
          method: "DELETE",
          headers: { Origin: "https://evil.example" },
        }),
      )
    ).status,
    403,
  );
});

test("chat proxy forwards only active context, validates output and never retries", async () => {
  const logs = mock.method(console, "error", () => {});
  const limit = mock.method(QuestionLimiter.prototype, "admit", async () => ({ allowed: true, retryAfter: 1800 }));
  const previousSecret = process.env.BETTER_AUTH_SECRET;
  const previousProxySecret = process.env.API_PROXY_SECRET;
  process.env.BETTER_AUTH_SECRET = "test-only-quota-secret";
  process.env.API_PROXY_SECRET = "test-only-proxy-secret";
  const received: unknown[] = [];
  let code = 200;
  const server = createServer(async (req, res) => {
    assert.equal(req.headers["x-nyaya-proxy-key"], "test-only-proxy-secret");
    let raw = "";
    for await (const part of req) raw += part;
    received.push(JSON.parse(raw));
    res.writeHead(code, { "Content-Type": "application/json" });
    res.end(
      JSON.stringify(
        code === 200 ? fixture : { error: {code: "sources_unavailable", message: "private internal provider details"} },
      ),
    );
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  assert.ok(address && typeof address !== "string");
  process.env.BACKEND_URL = `http://127.0.0.1:${address.port}`;
  try {
    const response = await POST(
      request({
        question: "A follow-up?",
        history: [
          { role: "user", content: "Only this conversation." },
          { role: "assistant", content: "Earlier bot reply." },
        ],
      }),
    );
    assert.equal(response.status, 200);
    assert.deepEqual((await response.json()).result, fixture);
    assert.equal(received.length, 1);
    assert.deepEqual(Object.keys(received[0] as object), [
      "question",
      "topic",
      "history",
    ]);
    assert.equal((received[0] as { topic: string }).topic, "auto");
    const manual = await POST(
      request({ question: "Only this topic?", topic: "consumer" }),
    );
    assert.equal(manual.status, 200);
    assert.equal((received[1] as { topic: string }).topic, "consumer");
    code = 503;
    const failed = await POST(
      request({ question: "Try another fictional question?" }),
    );
    assert.equal(failed.status, 503);
    assert.equal(received.length, 3);
    assert.equal((await failed.text()).includes("private internal"), false);
    assert.deepEqual(logs.mock.calls[0].arguments, ["answer_backend_failure", JSON.stringify({status:503,code:"sources_unavailable"})]);
  } finally {
    logs.mock.restore();
    limit.mock.restore();
    if (previousSecret === undefined) delete process.env.BETTER_AUTH_SECRET;
    else process.env.BETTER_AUTH_SECRET = previousSecret;
    if (previousProxySecret === undefined) delete process.env.API_PROXY_SECRET;
    else process.env.API_PROXY_SECRET = previousProxySecret;
    await new Promise<void>((resolve) => server.close(() => resolve()));
    delete process.env.BACKEND_URL;
  }
});

test("exhausted quotas and counter failures stop before the backend request", async () => {
  const previousSecret = process.env.BETTER_AUTH_SECRET;
  process.env.BETTER_AUTH_SECRET = "test-only-quota-secret";
  const limit = mock.method(QuestionLimiter.prototype, "admit", async () => ({ allowed: false, retryAfter: 1200 }));
  const backend = mock.method(globalThis, "fetch", async () => { throw new Error("Backend must not be called"); });
  try {
    const response = await POST(request({ question: "Fictional question?" }));
    assert.equal(response.status, 429);
    assert.equal(response.headers.get("Retry-After"), "1200");
    assert.match((await response.json()).error, /10 questions per 30 minutes/);
    assert.equal(backend.mock.callCount(), 0);
    limit.mock.mockImplementation(async () => { throw new Error("private database error"); });
    const failed = await POST(request({ question: "Fictional question?" }));
    assert.equal(failed.status, 503);
    assert.equal((await failed.text()).includes("private database"), false);
    assert.equal(backend.mock.callCount(), 0);
  } finally {
    limit.mock.restore();
    backend.mock.restore();
    if (previousSecret === undefined) delete process.env.BETTER_AUTH_SECRET;
    else process.env.BETTER_AUTH_SECRET = previousSecret;
  }
});

after(() => {
  delete process.env.BACKEND_URL;
});
