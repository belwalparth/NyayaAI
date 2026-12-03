import type { Answer } from "@/lib/contracts";

export default function AnswerView({ result }: { result: Answer }) {
  const { answer, sources } = result;
  return (
    <div className="answer-content">
      {answer.status === "insufficient_evidence" ? (
        <p className="coverage-message">
          The selected sources don’t establish an answer to this question.
        </p>
      ) : null}
      {[...answer.claims, ...answer.background].map((statement, index) => (
        <div key={index} className="answer-statement">
          <p>{statement.text}</p>
          <div className="citation-row">
            {statement.evidence.map((ref) => {
              const source = sources.find((s) => s.id === ref.id);
              return source ? (
                <a
                  key={ref.id}
                  href={`${source.url}#page=${source.pages[0] ?? 1}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="citation"
                  title={source.title}
                >
                  {source.provision}
                </a>
              ) : null;
            })}
          </div>
        </div>
      ))}
      {answer.clarifying_questions.length ? (
        <div className="clarifications">
          <strong>A little more context would help</strong>
          <ul>
            {answer.clarifying_questions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
          <p>
            Reply with the relevant facts below. Leave out identifying details.
          </p>
        </div>
      ) : null}
      {sources.length ? (
        <details className="source-details">
          <summary>Read the official sources ({sources.length})</summary>
          {sources.map((source) => (
            <div key={source.id} className="source-entry">
              <a href={source.url} target="_blank" rel="noopener noreferrer">
                {source.title}
              </a>
              <p>
                {source.provision} · Page {source.pages.join(", ")}
              </p>
              <p>{source.version_status}</p>
              <p>{source.effective_date_status}</p>
            </div>
          ))}
        </details>
      ) : null}
      <p className="answer-notice">{result.notice}</p>
    </div>
  );
}
