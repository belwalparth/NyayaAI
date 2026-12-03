import { randomUUID } from "node:crypto";
import type { Pool } from "pg";
import {
  answerSchema,
  answerText,
  type Answer,
  type Message,
} from "./contracts";
import { database } from "./database";

export const HISTORY_SCHEMA = `
CREATE TABLE IF NOT EXISTS conversations (
  id uuid PRIMARY KEY, user_id text NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
  title text NOT NULL CHECK (length(title) <= 120), created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(id, user_id)
);
CREATE TABLE IF NOT EXISTS messages (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  conversation_id uuid NOT NULL, user_id text NOT NULL,
  role text NOT NULL CHECK(role IN ('user','assistant')),
  content text NOT NULL CHECK(length(content) <= 2000), answer jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(conversation_id,user_id) REFERENCES conversations(id,user_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS messages_owner_chat ON messages(user_id,conversation_id,id);
CREATE INDEX IF NOT EXISTS messages_expiry ON messages(created_at);
`;

export class HistoryStore {
  constructor(private pool: Pool = database()) {}
  async list(userId: string) {
    const { rows } = await this.pool.query(
      `SELECT c.id, c.title, max(m.created_at) AS updated_at
      FROM conversations c JOIN messages m ON m.conversation_id=c.id AND m.user_id=c.user_id
      WHERE c.user_id=$1 AND m.created_at > now()-interval '7 days'
      GROUP BY c.id ORDER BY updated_at DESC LIMIT 20`,
      [userId],
    );
    return rows;
  }
  async load(userId: string, conversationId: string) {
    const { rows } = await this.pool.query(
      `SELECT role,content,answer,created_at FROM messages
      WHERE user_id=$1 AND conversation_id=$2 AND created_at > now()-interval '7 days'
      ORDER BY id LIMIT 50`,
      [userId, conversationId],
    );
    if (!rows.length) return null;
    return rows as {
      role: "user" | "assistant";
      content: string;
      answer: Answer | null;
      created_at: Date;
    }[];
  }
  async checkCapacity(userId: string, conversationId: string | null) {
    if (conversationId) {
      const rows = await this.load(userId, conversationId);
      if (!rows) throw new Error("That chat has expired or is unavailable.");
      if (rows.length >= 50)
        throw new Error("This chat is full. Start a new question.");
      return rows.map(({ role, content }) => ({ role, content })) as Message[];
    }
    if ((await this.list(userId)).length >= 20)
      throw new Error("Delete an old chat before saving another.");
    return [];
  }
  async save(
    userId: string,
    conversationId: string | null,
    question: string,
    answer: Answer,
  ) {
    answer = answerSchema.parse(answer);
    const client = await this.pool.connect();
    try {
      await client.query("BEGIN");
      // Serialize this owner's quota checks/writes; never lock another owner's row.
      const owner = await client.query(
        'SELECT id FROM "user" WHERE id=$1 FOR UPDATE',
        [userId],
      );
      if (!owner.rowCount) throw new Error("Account unavailable.");
      await client.query(
        "DELETE FROM messages WHERE user_id=$1 AND created_at <= now()-interval '7 days'",
        [userId],
      );
      await client.query(
        `DELETE FROM conversations c WHERE c.user_id=$1 AND NOT EXISTS
        (SELECT 1 FROM messages m WHERE m.conversation_id=c.id)`,
        [userId],
      );
      const id = conversationId ?? randomUUID();
      if (conversationId) {
        const count = await client.query(
          `SELECT count(*)::int AS n FROM messages WHERE user_id=$1 AND conversation_id=$2`,
          [userId, id],
        );
        if (!count.rows[0].n || count.rows[0].n >= 50)
          throw new Error("Chat unavailable or full.");
      } else {
        const count = await client.query(
          "SELECT count(*)::int AS n FROM conversations WHERE user_id=$1",
          [userId],
        );
        if (count.rows[0].n >= 20) throw new Error("Saved-chat limit reached.");
        await client.query(
          "INSERT INTO conversations(id,user_id,title) VALUES($1,$2,$3)",
          [id, userId, question.slice(0, 120)],
        );
      }
      await client.query(
        `INSERT INTO messages(conversation_id,user_id,role,content,answer) VALUES
        ($1,$2,'user',$3,NULL), ($1,$2,'assistant',$4,$5::jsonb)`,
        [
          id,
          userId,
          question,
          answerText(answer).slice(0, 2000),
          JSON.stringify(answer),
        ],
      );
      await client.query("COMMIT");
      return id;
    } catch (cause) {
      await client.query("ROLLBACK");
      throw cause;
    } finally {
      client.release();
    }
  }
  async delete(userId: string, conversationId: string | null) {
    await this.pool.query(
      "DELETE FROM conversations WHERE user_id=$1 AND ($2::uuid IS NULL OR id=$2)",
      [userId, conversationId],
    );
  }
  async cleanup() {
    // Reads exclude expired rows even when this physical cleanup job has not run yet.
    const result = await this.pool.query(
      "DELETE FROM messages WHERE created_at <= now()-interval '7 days'",
    );
    await this.pool.query(
      "DELETE FROM conversations c WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id=c.id)",
    );
    return result.rowCount ?? 0;
  }
}
