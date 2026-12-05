"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import Icon from "./Icon";
const ChatPanel = dynamic(() => import("./ChatPanel"), { ssr: false });
const common = [
  {
    icon: "bag",
    category: "PURCHASES",
    title: "Bought something that doesn’t work?",
    question:
      "I bought a defective product for personal use. What consumer rights should I understand?",
  },
  {
    icon: "receipt",
    category: "REFUNDS",
    title: "Still waiting for a promised refund?",
    question:
      "A seller promised me a refund but has not paid it. What facts matter when understanding my consumer rights?",
  },
  {
    icon: "shield",
    category: "ADVERTISEMENTS",
    title: "Did the advertisement promise more?",
    question:
      "What does the Consumer Protection Act say about misleading advertisements and the relevant safeguards?",
  },
  {
    icon: "book",
    category: "THE BASICS",
    title: "Am I considered a consumer?",
    question:
      "Who counts as a consumer under the Consumer Protection Act, and what qualifications apply?",
  },
  {
    icon: "scales",
    category: "COMPLAINTS",
    title: "Thinking about making a complaint?",
    question:
      "What facts should I provide to understand whether a consumer complaint may be relevant to my situation?",
  },
  {
    icon: "chat",
    category: "RESOLVING A DISPUTE",
    title: "Could mediation be an option?",
    question:
      "When can a consumer dispute be referred for mediation, and what facts would you need from me?",
  },
];

export default function Home({
  initialOpen = false,
}: {
  initialOpen?: boolean;
}) {
  const [chat, setChat] = useState<{ prompt: string; revision: number } | null>(
    initialOpen ? { prompt: "", revision: 0 } : null,
  );
  const [chatOpen, setChatOpen] = useState(initialOpen);
  useEffect(() => {
    if (initialOpen && !window.history.state?.nyayaChat) {
      const home = new URL(window.location.href);
      home.searchParams.delete("chat");
      window.history.replaceState(window.history.state, "", home);
      const active = new URL(home);
      active.searchParams.set("chat", "1");
      window.history.pushState({ ...window.history.state, nyayaChat: true }, "", active);
    }
    const navigate = () => setChatOpen(Boolean(window.history.state?.nyayaChat));
    window.addEventListener("popstate", navigate);
    return () => window.removeEventListener("popstate", navigate);
  }, [initialOpen]);
  const ask = (prompt = "") => {
    if (prompt || !chat) setChat((previous) => ({ prompt, revision: (previous?.revision ?? 0) + 1 }));
    if (!window.history.state?.nyayaChat) {
      const active = new URL(window.location.href);
      active.searchParams.set("chat", "1");
      window.history.pushState({ ...window.history.state, nyayaChat: true }, "", active);
    }
    setChatOpen(true);
  };
  const minimize = () => {
    setChatOpen(false);
    if (window.history.state?.nyayaChat) window.history.back();
  };
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <a className="wordmark" href="#" aria-label="NyayaAI home">
          <span className="brand-icon">
            <Icon name="scales" size={27} />
          </span>
          Nyaya<span>AI</span>
        </a>
        <nav aria-label="Main navigation">
          <a href="#questions">Explore questions</a>
          <a href="#approach">Our approach</a>
          <a href="#coverage">Sources & coverage</a>
        </nav>
        <button className="header-ask" onClick={() => ask()}>
          Ask NyayaAI <Icon name="chat" size={18} />
        </button>
      </header>
      <main id="main">
        <section className="hero">
          <div className="preamble-watermark" aria-hidden="true">
            <span>WE, THE PEOPLE</span>
            <span>OF INDIA</span>
            <div className="preamble-values">
              <span>Justice.</span>
              <span>Liberty.</span>
              <span>Equality.</span>
              <span>Fraternity.</span>
            </div>
          </div>
          <div className="preamble-orbit" aria-hidden="true" />
          <div className="hero-content">
            <div className="eyebrow">
              <span className="little-rule" /> LEGAL AWARENESS. FOR EVERY
              CITIZEN.
            </div>
            <h1>
              Your rights.
              <br />
              In <em>your hands.</em>
            </h1>
            <p className="hero-description">
              The law shouldn’t feel out of reach. Understand everyday legal
              questions in plain language, with official sources you can read
              for yourself.
            </p>
            <div className="hero-actions">
              <button className="button-primary" onClick={() => ask()}>
                <Icon name="chat" size={20} /> Ask about your situation
              </button>
              <a className="button-secondary" href="#questions">
                Explore common questions
              </a>
            </div>
            <p className="hero-footnote">
              <Icon name="shield" size={16} /> Starting with consumer rights in
              India. No account needed to ask.
            </p>
            <a
              className="preamble-source"
              href="https://www.legislative.gov.in/static/uploads/2025/07/359f70a69695affb9d72f8393102bd2e.pdf#page=59"
              target="_blank"
              rel="noopener noreferrer"
            >
              Preamble · abridged typographic excerpt
            </a>
          </div>
          <svg
            className="theme-transition"
            viewBox="0 0 1440 220"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path d="M0 60C360 220 720-40 1440 80V220H0Z" fill="#dce4d7" />
            <path d="M0 100C420 0 840 240 1440 90V220H0Z" fill="#182c35" />
            <path d="M0 96C420-4 840 236 1440 86" fill="none" stroke="#c4a46a" strokeWidth="2" />
            <path d="M0 150C500 50 900 230 1440 140V220H0Z" fill="#f8f6f0" />
          </svg>
        </section>
        <div className="principles-strip">
          <span>
            <Icon name="book" size={19} /> Plain-language explanations
          </span>
          <span>
            <Icon name="receipt" size={19} /> Official sources, always visible
          </span>
          <span>
            <Icon name="shield" size={19} /> Your questions, your choice
          </span>
        </div>
        <section className="questions section-wrap" id="questions">
          <div className="section-heading">
            <div>
              <span className="eyebrow">A GOOD PLACE TO START</span>
              <h2>
                Everyday questions.
                <br />
                <em>A little more clarity.</em>
              </h2>
            </div>
            <p>
              Start with a common concern, or ask a question in your own words.
              These examples cover our current consumer-law collection.
            </p>
          </div>
          <div className="question-grid">
            {common.map((item) => (
              <button
                className="question-card"
                key={item.category}
                onClick={() => ask(item.question)}
              >
                <span className="card-icon">
                  <Icon name={item.icon} size={26} />
                </span>
                <span className="card-category">{item.category}</span>
                <h3>{item.title}</h3>
                <span className="card-action">
                  Explore this question <Icon name="chat" size={17} />
                </span>
              </button>
            ))}
          </div>
        </section>
        <section className="approach section-wrap" id="approach">
          <div className="approach-intro">
            <span className="eyebrow">AWARENESS BEFORE ACTION</span>
            <h2>
              Clarity you can
              <br />
              <em>look into.</em>
            </h2>
            <p>
              Understanding your rights starts with understanding where the
              information comes from.
            </p>
          </div>
          <div className="approach-steps">
            <article>
              <Icon name="chat" size={24} />
              <div>
                <h3>Tell us what happened.</h3>
                <p>
                  Use your own words. If an important fact is missing, the
                  assistant will ask.
                </p>
              </div>
            </article>
            <article>
              <Icon name="book" size={24} />
              <div>
                <h3>Understand the source.</h3>
                <p>
                  Read an explanation alongside the official Act, section or
                  supporting rule it cites.
                </p>
              </div>
            </article>
            <article>
              <Icon name="shield" size={24} />
              <div>
                <h3>Know the limits.</h3>
                <p>
                  When the selected documents don’t answer a question, the
                  assistant should say so. It doesn’t promise outcomes or
                  replace a lawyer.
                </p>
              </div>
            </article>
          </div>
        </section>
        <section className="coverage section-wrap" id="coverage">
          <div className="section-heading">
            <div>
              <span className="eyebrow">GROWING CAREFULLY</span>
              <h2>
                A focused beginning.
                <br />
                <em>An honest scope.</em>
              </h2>
            </div>
            <p>
              We’re starting small so you can see exactly what is covered. This
              is a selected document collection, not a complete statement of
              current law.
            </p>
          </div>
          <div className="domain-list">
            <div className="domain active">
              <Icon name="bag" />
              <h3>Consumer rights</h3>
              <span>Available now</span>
            </div>
            <div className="domain">
              <Icon name="receipt" />
              <h3>Motor & traffic</h3>
              <span>Planned</span>
            </div>
            <div className="domain">
              <Icon name="book" />
              <h3>Basic rights</h3>
              <span>Planned</span>
            </div>
            <div className="domain">
              <Icon name="shield" />
              <h3>Rental housing</h3>
              <span>Planned</span>
            </div>
          </div>
          <details className="collection-details">
            <summary>What’s in the current collection?</summary>
            <p>
              The Consumer Protection Act, 2019, plus selected correction,
              commencement, jurisdiction, fee and appointment instruments.
              Historical amendments, judgments and case-specific applicability
              may be missing.
            </p>
            <div>
              <a
                href="https://consumeraffairs.gov.in/public/upload/files/CP%20Act%202019_1732700731.pdf"
                target="_blank"
                rel="noopener noreferrer"
              >
                Read the original Act
              </a>
              <a
                href="https://consumeraffairs.gov.in/pages/consumer-protection-acts"
                target="_blank"
                rel="noopener noreferrer"
              >
                Official consumer-law sources
              </a>
            </div>
          </details>
        </section>
        <section className="closing-banner">
          <div>
            <span className="eyebrow">YOUR QUESTION IS A START</span>
            <h2>
              Make understanding
              <br />
              your rights a little easier.
            </h2>
          </div>
          <button className="button-light" onClick={() => ask()}>
            <Icon name="chat" size={20} /> Let’s talk about it
          </button>
        </section>
      </main>
      <footer className="site-footer">
        <div>
          <a className="wordmark" href="#">
            Nyaya<span>AI</span>
          </a>
          <p>Legal awareness. In everyday language.</p>
          <a
            href="https://portfolio-pi-six-954qi95541.vercel.app/"
            target="_blank"
            rel="noopener noreferrer"
          >
            Built by the developer
          </a>
        </div>
        <p>
          An independent learning project. Not a government service.
          <br />
          Legal information, not definitive legal advice.
        </p>
        <a href="#coverage">Sources & limitations</a>
      </footer>
      <button
        className="chat-launcher"
        onClick={() => ask()}
        aria-label="Open NyayaAI assistant"
      >
        <Icon name="chat" size={22} />
        <span>Ask NyayaAI</span>
      </button>
      {chat ? (
        <ChatPanel key={chat.revision} prompt={chat.prompt} open={chatOpen} onClose={minimize} />
      ) : null}
    </>
  );
}
