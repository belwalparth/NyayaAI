import { HistoryStore } from "../lib/history";
import { closeDatabase } from "../lib/database";
import { QuestionLimiter } from "../lib/question-limit";
try {
  console.log(
    `Expired messages deleted: ${await new HistoryStore().cleanup()}`,
  );
  await new QuestionLimiter().cleanup();
} catch {
  console.error(
    "History cleanup failed; expired messages remain excluded from reads.",
  );
  process.exitCode = 1;
} finally {
  await closeDatabase();
}
