import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";
import { Pool } from "pg";
import { QUESTION_LIMIT_SCHEMA, QuestionLimiter, questionSubject } from "../lib/question-limit";

test("identities use server sessions or a trusted platform IP, never arbitrary forwarded values", () => {
  const previous = { secret: process.env.BETTER_AUTH_SECRET, vercel: process.env.VERCEL, mode: process.env.NODE_ENV };
  process.env.BETTER_AUTH_SECRET = "test-only-quota-secret";
  process.env.VERCEL = "1";
  try {
    const a = new Headers({ "x-vercel-forwarded-for": "192.0.2.1", "x-forwarded-for": "spoofed" });
    const b = new Headers({ "x-vercel-forwarded-for": "192.0.2.2", "x-user-id": "spoofed" });
    assert.equal(questionSubject(a, "account-a"), questionSubject(b, "account-a"));
    assert.notEqual(questionSubject(a, "account-a"), questionSubject(a, "account-b"));
    assert.notEqual(questionSubject(a, null), questionSubject(b, null));
    assert.match(questionSubject(a, null), /^[a-f0-9]{64}$/);
    assert.throws(() => questionSubject(new Headers({ "x-forwarded-for": "192.0.2.1" }), null));
    assert.throws(() => questionSubject(new Headers({ "x-vercel-forwarded-for": "192.0.2.1, 192.0.2.2" }), null));
    assert.equal(
      questionSubject(new Headers({ "x-vercel-forwarded-for": "2001:db8::1" }), null),
      questionSubject(new Headers({ "x-vercel-forwarded-for": "2001:0db8:0:0:0:0:0:1" }), null),
    );
    delete process.env.VERCEL;
    Object.assign(process.env, { NODE_ENV: "production" });
    assert.throws(() => questionSubject(a, null));
    assert.doesNotThrow(() => questionSubject(a, "account-a"));
    Object.assign(process.env, { NODE_ENV: "development" });
    assert.equal(questionSubject(a, null), questionSubject(b, null));
    delete process.env.BETTER_AUTH_SECRET;
    assert.throws(() => questionSubject(a, "account-a"));
  } finally {
    for (const [key, value] of [["BETTER_AUTH_SECRET", previous.secret], ["VERCEL", previous.vercel], ["NODE_ENV", previous.mode]]) {
      if (value === undefined) delete process.env[key!];
      else process.env[key!] = value;
    }
  }
});

test("PostgreSQL: concurrent quota, independent users, expiration and cleanup", { skip: !process.env.TEST_AUTH_DATABASE_URL }, async () => {
  const url = process.env.TEST_AUTH_DATABASE_URL!;
  assert.ok(["db", "localhost", "127.0.0.1"].includes(new URL(url).hostname));
  const schema = `test_quota_${randomUUID().replaceAll("-", "")}`;
  const pool = new Pool({ connectionString: url, options: `-c search_path=${schema},public` });
  try {
    await pool.query(`CREATE SCHEMA ${schema}`);
    await pool.query(QUESTION_LIMIT_SCHEMA);
    const limiter = new QuestionLimiter(pool);
    const attempts = await Promise.all(Array.from({ length: 20 }, () => limiter.admit("a".repeat(64))));
    assert.equal(attempts.filter((a) => a.allowed).length, 10);
    assert.ok(attempts.every((a) => a.retryAfter > 0 && a.retryAfter <= 1800));
    const reset = (await pool.query("SELECT reset_at FROM question_limits WHERE subject=$1", ["a".repeat(64)])).rows[0].reset_at;
    assert.equal((await limiter.admit("a".repeat(64))).allowed, false);
    assert.equal((await pool.query("SELECT reset_at FROM question_limits WHERE subject=$1", ["a".repeat(64)])).rows[0].reset_at.getTime(), reset.getTime());
    assert.equal((await limiter.admit("b".repeat(64))).allowed, true);
    await pool.query("UPDATE question_limits SET reset_at=now()-interval '1 second' WHERE subject=$1", ["a".repeat(64)]);
    assert.equal((await limiter.admit("a".repeat(64))).allowed, true);
    assert.equal((await pool.query("SELECT used FROM question_limits WHERE subject=$1", ["a".repeat(64)])).rows[0].used, 1);
    await pool.query("UPDATE question_limits SET reset_at=now()-interval '1 second' WHERE subject=$1", ["b".repeat(64)]);
    assert.equal(await limiter.cleanup(), 1);
    await assert.rejects(limiter.admit("not-a-subject"));
  } finally {
    await pool.query(`DROP SCHEMA IF EXISTS ${schema} CASCADE`);
    await pool.end();
  }
});
