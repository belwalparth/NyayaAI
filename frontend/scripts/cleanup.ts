import { HistoryStore } from "../lib/history";
import { closeDatabase } from "../lib/database";
try {
  console.log(
    `Expired messages deleted: ${await new HistoryStore().cleanup()}`,
  );
} catch {
  console.error(
    "History cleanup failed; expired messages remain excluded from reads.",
  );
  process.exitCode = 1;
} finally {
  await closeDatabase();
}
