"use client";

import { useRef, useState, type CSSProperties } from "react";
import { FAQ_SOURCES, FAQ_SOURCE_CHECKED, LIFE_SECTIONS, type LifeTopic } from "@/lib/life-sections";
import Icon from "./Icon";

export default function LifeExplorer({ onAsk, sectionId, onSectionChange }: {
  onAsk: (prompt: string, topic: LifeTopic) => void;
  sectionId: LifeTopic;
  onSectionChange: (topic: LifeTopic) => void;
}) {
  const [questionId, setQuestionId] = useState(LIFE_SECTIONS[0].questions[0].id);
  const answerRef = useRef<HTMLElement>(null);
  const section = LIFE_SECTIONS.find((item) => item.id === sectionId) ?? LIFE_SECTIONS[0];
  const question = section.questions.find((item) => item.id === questionId) ?? section.questions[0];

  function chooseQuestion(id: string) {
    setQuestionId(id);
    if (window.matchMedia("(max-width: 760px)").matches) {
      requestAnimationFrame(() => answerRef.current?.scrollIntoView({
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
        block: "nearest",
      }));
    }
  }

  return (
    <section className="life-explorer section-wrap" id="questions" aria-labelledby="life-title">
      <div className="section-heading">
        <div><span className="eyebrow">THE LAW, WHERE LIFE HAPPENS</span><h2 id="life-title">A little clarity.<br /><em>For every part of life.</em></h2></div>
        <p>Choose an area of life. Explore six common questions, with a clear answer and official sources ready to read.</p>
      </div>
      <div className="life-grid" aria-label="Areas of life">
        {LIFE_SECTIONS.map((item, index) => (
          <button type="button" key={item.id} className={`life-card ${item.id === section.id ? "is-selected" : ""}`}
            aria-pressed={item.id === section.id} aria-controls="section-questions"
            style={{ "--section-accent": item.accent, "--card-index": index } as CSSProperties}
            onClick={() => { onSectionChange(item.id); setQuestionId(item.questions[0].id); }}>
            <span className="life-card-top"><span className="life-icon"><Icon name={item.icon} size={25} /></span><span className="life-count">06 questions <Icon name="arrow" size={16} /></span></span>
            <span className="life-label">{item.label}</span><span className="life-description">{item.description}</span>
          </button>
        ))}
      </div>
      <div id="section-questions" className="faq-panel" style={{ "--section-accent": section.accent } as CSSProperties}>
        <div className="faq-picker">
          <div className="faq-section-label"><Icon name={section.icon} size={19} /><span>{section.label}</span></div>
          <h3>What would you<br />like to understand?</h3>
          <ol className="faq-list">
            {section.questions.map((item, index) => (
              <li key={item.id}><button type="button" id={`question-${item.id}`} aria-expanded={item.id === question.id}
                aria-controls="quick-answer" className={item.id === question.id ? "is-selected" : ""} onClick={() => chooseQuestion(item.id)}>
                <span className="faq-number" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span><span>{item.question}</span><Icon name="arrow" size={17} />
              </button></li>
            ))}
          </ol>
        </div>
        <article id="quick-answer" className="quick-answer" ref={answerRef} aria-labelledby="quick-answer-title" aria-live="polite">
          <div key={question.id} className="quick-answer-body">
            <span className="quick-answer-label"><span className="status-dot" /> QUICK ANSWER <span>Ready to read</span></span>
            <h3 id="quick-answer-title">{question.question}</h3>
            {question.answer.map((paragraph) => <p className="quick-answer-text" key={paragraph}>{paragraph}</p>)}
            <p className="quick-answer-scope"><Icon name="info" size={16} /><span>{question.note ?? section.scope}</span></p>
            <div className="quick-sources"><span className="eyebrow">LOOK INTO THE SOURCE</span>
              {question.sources.map((id) => <a key={id} href={FAQ_SOURCES[id].url} title={FAQ_SOURCES[id].scope} target="_blank" rel="noopener noreferrer"><Icon name="book" size={16} />{FAQ_SOURCES[id].title}<Icon name="external" size={14} /></a>)}
            </div>
            <div className="quick-answer-bottom"><span>Source notes · {FAQ_SOURCE_CHECKED}<br />General information, not a decision on your case.</span>
              <button type="button" className="faq-followup" onClick={() => onAsk(`${question.question}\nMy situation: `, section.id)}>Ask about my situation <Icon name="chat" size={17} /></button>
            </div>
          </div>
        </article>
      </div>
      <p className="faq-footer-note"><Icon name="shield" size={16} /> Quick answers are prepared information. Custom chat answers use the sources available in the assistant; local rules, dates and facts can affect the answer.</p>
    </section>
  );
}
