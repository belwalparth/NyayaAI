import type { Answer } from "@/lib/contracts";

export default function AnswerView({ result }: { result: Answer }) {
  const { answer, sources } = result;
  const renderStatement = (statement: Answer["answer"]["claims"][number]) => (
    <>
      <p>{statement.text}</p>
      <div className="citation-row">
        {statement.evidence.map((ref) => {
          const source = sources.find((s) => s.id === ref.id);
          return source ? (
            <a key={ref.id} href={source.pages.length ? `${source.url}#page=${source.pages[0]}` : source.url}
              target="_blank" rel="noopener noreferrer" className="citation" title={source.title}>
              {source.provision}
            </a>
          ) : null;
        })}
      </div>
    </>
  );
  return (
    <div className="answer-content">
      {answer.supportive_opening ? <p className="answer-opening">{answer.supportive_opening}</p> : null}
      {answer.status === "insufficient_evidence" ? (
        <p className="coverage-message">
          I don’t have enough information in these sources to give you a reliable answer.
        </p>
      ) : null}
      {answer.claims[0] ? <div className="answer-statement">{renderStatement(answer.claims[0])}</div> : null}
      {answer.claims.length > 1 ? (
        <ul className="answer-points">
          {answer.claims.slice(1).map((statement, index) => (
            <li key={index} className="answer-statement">{renderStatement(statement)}</li>
          ))}
        </ul>
      ) : null}
      {answer.background.map((statement, index) => (
        <div key={index} className="answer-statement">
          {renderStatement(statement)}
        </div>
      ))}
      {answer.clarifying_questions.length ? (
        <div className="clarifications">
          <strong>If you’d like a more specific answer</strong>
          <ul>
            {answer.clarifying_questions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
          <p>
            You can share these details below. This is optional; leave out identifying details.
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
                {source.provision}{source.pages.length ? ` · Page ${source.pages.join(", ")}` : " · Official webpage"}
              </p>
              <p>{source.version_status}</p>
              <p>{source.effective_date_status}</p>
            </div>
          ))}
        </details>
      ) : null}
      <details className="answer-notice">
        <summary>Source coverage &amp; limitations</summary>
        <p>{result.notice}</p>
      </details>
    </div>
  );
}
