import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";
import { Pool } from "pg";
import { getMigrations } from "better-auth/db/migration";
import { HISTORY_SCHEMA, HistoryStore } from "../lib/history";
import type { Answer } from "../lib/contracts";

test(
  "real PostgreSQL: ownership, expiry, no renewal, deletion and concurrent quotas",
  { skip: !process.env.TEST_AUTH_DATABASE_URL },
  async () => {
    const url = process.env.TEST_AUTH_DATABASE_URL!;
    assert.ok(
      ["db", "localhost", "127.0.0.1"].includes(new URL(url).hostname),
      "Use an explicit local disposable test database",
    );
    const schema = `test_web_${randomUUID().replaceAll("-", "")}`;
    assert.match(schema, /^test_web_[a-f0-9]{32}$/);
    const pool = new Pool({
      connectionString: url,
      options: `-c search_path=${schema},public`,
    });
    const answer: Answer = {
      answer: {
        status: "insufficient_evidence",
        claims: [],
        background: [],
        clarifying_questions: [],
        limitations: ["Fictional fixture."],
      },
      sources: [],
      notice: "Fictional test output.",
      validation: {
        citation_ids_checked: true,
        quotes_matched: true,
        claim_support_verified: false,
      },
    };
    try {
      await pool.query(`CREATE SCHEMA ${schema}`);
      const migration = await getMigrations({
        database: pool,
        secret: "test-only-secret-with-at-least-thirty-two-characters",
        baseURL: "http://localhost:3000",
        logger: { disabled: true },
      });
      await migration.runMigrations();
      await pool.query(HISTORY_SCHEMA);
      await pool.query(`INSERT INTO "user"(id,name,email,"emailVerified","createdAt","updatedAt") VALUES
      ('owner-a','Fixture A','a@example.invalid',true,now(),now()),('owner-b','Fixture B','b@example.invalid',true,now(),now())`);
      const store = new HistoryStore(pool);
      const id = await store.save(
        "owner-a",
        null,
        "Fictional question",
        answer,
      );
      assert.equal((await store.load("owner-a", id))?.length, 2);
      assert.equal((await store.load("owner-a", id))?.[0].topic, "auto");
      await assert.rejects(store.checkCapacity("owner-a", id, "consumer"));
      await assert.rejects(
        store.save("owner-a", id, "Changed scope", answer, "consumer"),
      );
      const manualId = await store.save(
        "owner-a",
        null,
        "Manual topic",
        answer,
        "women_safety",
      );
      assert.equal(
        (await store.load("owner-a", manualId))?.[0].topic,
        "women_safety",
      );
      assert.equal(
        (await store.checkCapacity("owner-a", manualId, "women_safety")).length,
        2,
      );
      const cyberId = await store.save("owner-a", null, "Fictional cyber topic", answer, "cyber_digital");
      assert.equal((await store.load("owner-a", cyberId))?.[0].topic, "cyber_digital");
      await store.delete("owner-a", cyberId);
      assert.equal(await store.load("owner-b", id), null);
      await assert.rejects(
        store.save("owner-b", id, "Forbidden write", answer),
      );
      await store.delete("owner-b", id);
      assert.equal((await store.load("owner-a", id))?.length, 2);
      await pool.query(
        "UPDATE messages SET created_at=now()-interval '6 days' WHERE conversation_id=$1",
        [id],
      );
      const before = (await store.load("owner-a", id))![0].created_at.getTime();
      await store.save("owner-a", id, "A new turn", answer);
      assert.equal(
        (await store.load("owner-a", id))![0].created_at.getTime(),
        before,
      );
      await pool.query(
        "UPDATE messages SET created_at=now()-interval '8 days' WHERE conversation_id=$1 AND content='Fictional question'",
        [id],
      );
      assert.equal((await store.load("owner-a", id))?.length, 3);
      assert.equal(await store.cleanup(), 1);
      await store.delete("owner-a", null);
      assert.deepEqual(await store.list("owner-a"), []);
      for (let i = 0; i < 19; i++)
        await store.save("owner-b", null, `Chat ${i}`, answer);
      const concurrent = await Promise.allSettled([
        store.save("owner-b", null, "Last allowed", answer),
        store.save("owner-b", null, "Over quota", answer),
      ]);
      assert.equal(
        concurrent.filter((r) => r.status === "fulfilled").length,
        1,
      );
      assert.equal((await store.list("owner-b")).length, 20);
      const chat = (await store.list("owner-b"))[0].id;
      for (let i = 0; i < 24; i++)
        await store.save("owner-b", chat, `Turn ${i}`, answer);
      await assert.rejects(store.checkCapacity("owner-b", chat));
      await assert.rejects(
        store.save("owner-b", chat, "Over message limit", answer),
      );
    } finally {
      await pool.query(`DROP SCHEMA IF EXISTS ${schema} CASCADE`);
      await pool.end();
    }
  },
);
