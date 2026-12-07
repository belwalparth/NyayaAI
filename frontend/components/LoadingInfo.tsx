"use client";

import { useState } from "react";
import type { Topic } from "@/lib/contracts";
import { FAQ_SOURCES, GENERAL_LOADING_TIPS, sectionFor } from "@/lib/life-sections";
import Icon from "./Icon";

export default function LoadingInfo({ topic }: { topic: Topic }) {
  const [index, setIndex] = useState(0);
  const section = sectionFor(topic);
  const facts = section?.questions ?? GENERAL_LOADING_TIPS;
  const fact = facts[index % facts.length];
  return (
    <section className="loading-info" aria-label="Answer preparation">
      <div className="loading-heading" role="status"><span className="loading-emblem" aria-hidden="true"><Icon name="scales" size={21} /></span>
        <div><strong>Preparing your answer<span className="loading-dots" aria-hidden="true"><i /><i /><i /></span></strong><p>You can explore a useful fact while you wait.</p></div>
      </div>
      <div className="loading-track" aria-hidden="true"><span /></div>
      <div className="waiting-fact">
        <span className="eyebrow">WHILE YOU’RE WAITING{section ? ` · ${section.shortLabel.toUpperCase()}` : ""}</span>
        <h4>{fact.question}</h4>
        {fact.answer.map((text) => <p key={text}>{text}</p>)}
        {section ? <p className="waiting-scope">{section.scope}</p> : null}
        <div className="waiting-fact-bottom"><div>{fact.sources.map((id) => <a key={id} href={FAQ_SOURCES[id].url} aria-label={FAQ_SOURCES[id].title} title={FAQ_SOURCES[id].title} target="_blank" rel="noopener noreferrer">Official source <Icon name="external" size={12} /></a>)}</div>
          <button type="button" onClick={() => setIndex((value) => value + 1)} aria-label="Show another general-information fact">Another fact <Icon name="arrow" size={14} /></button>
        </div>
        <small>General information, separate from the answer being prepared.</small>
      </div>
    </section>
  );
}
