import { z } from "zod";

export const topicSchema = z.enum([
  "auto",
  "consumer",
  "motor_traffic",
  "basic_rights",
  "rental",
  "criminal",
  "women_safety",
  "cyber_digital",
]);
export type Topic = z.infer<typeof topicSchema>;
export const topicCatalogSchema = z.object({
  local_preview: z.boolean().default(false),
  scope_notice: z.string().default(""),
  topics: z.array(
    z.object({
      id: topicSchema,
      label: z.string(),
      available: z.boolean(),
      document_count: z.number().int().nonnegative(),
    }),
  ),
});

export const messageSchema = z
  .object({
    role: z.enum(["user", "assistant"]),
    content: z.string().trim().min(1).max(2000),
  })
  .strict();
export type Message = z.infer<typeof messageSchema>;
export const chatRequestSchema = z
  .object({
    question: z.string().trim().min(1).max(2000),
    topic: topicSchema.default("auto"),
    history: z.array(messageSchema).max(50).default([]),
    saveHistory: z.boolean().default(false),
    conversationId: z.uuid().nullable().default(null),
  })
  .strict();

const statement = z
  .object({
    text: z.string().min(1).max(1200),
    evidence: z
      .array(z.object({ id: z.string().regex(/^E[1-9]\d*$/) }).strict())
      .min(1)
      .max(5),
  })
  .strict();
const officialURL = z.url().refine((value) => {
  const u = new URL(value);
  return (
    u.protocol === "https:" &&
    !u.username &&
    !u.password &&
    (!u.port || u.port === "443") &&
    (u.hostname.endsWith(".gov.in") || u.hostname.endsWith(".nic.in") ||
      ["cert-in.org.in", "www.cert-in.org.in"].includes(u.hostname))
  );
});
export const answerSchema = z
  .object({
    answer: z
      .object({
        supportive_opening: z.enum(["", "I'm sorry you're dealing with this.", "That sounds difficult to deal with."]).optional(),
        status: z.enum([
          "answered",
          "needs_clarification",
          "insufficient_evidence",
        ]),
        claims: z.array(statement).max(6),
        background: z.array(statement).max(2),
        clarifying_questions: z.array(z.string().max(500)).max(3),
        limitations: z.array(z.string()).min(1).max(5),
      })
      .strict(),
    sources: z.array(
      z
        .object({
          id: z.string(),
          document_id: z.string(),
          title: z.string(),
          provision: z.string(),
          pages: z.array(z.number().int().positive()),
          url: officialURL,
          jurisdiction: z.string(),
          version_status: z.string(),
          effective_date_status: z.string(),
          verified_at: z.string().nullable(),
        })
        .strict(),
    ),
    notice: z.string(),
    validation: z
      .object({
        citation_ids_checked: z.literal(true),
        quotes_matched: z.literal(true),
        claim_support_verified: z.literal(false),
      })
      .strict(),
  })
  .strict()
  .superRefine((result, ctx) => {
    const { answer, sources } = result;
    const used = new Set(
      [...answer.claims, ...answer.background].flatMap((s) =>
        s.evidence.map((e) => e.id),
      ),
    );
    if (
      Boolean(answer.claims.length) !== (answer.status === "answered") ||
      Boolean(answer.clarifying_questions.length) !==
        (answer.status === "needs_clarification") ||
      used.size !== sources.length ||
      sources.some((s) => !used.has(s.id)) ||
      new Set(sources.map((s) => s.id)).size !== sources.length
    ) {
      ctx.addIssue({ code: "custom", message: "Inconsistent public answer." });
    }
  });
export type Answer = z.infer<typeof answerSchema>;
export type Turn = { question: string; result: Answer; createdAt?: string };

export function answerText(result: Answer): string {
  return (
    [...result.answer.claims, ...result.answer.background]
      .map((s) => s.text)
      .concat(result.answer.clarifying_questions)
      .join("\n") || "The selected sources do not establish an answer."
  );
}
