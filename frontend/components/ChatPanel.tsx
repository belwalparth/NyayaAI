"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createAuthClient } from "better-auth/react";
import {
  answerSchema,
  answerText,
  topicSchema,
  topicCatalogSchema,
  type Topic,
  type Turn,
} from "@/lib/contracts";
import AnswerView from "./AnswerView";
import Icon from "./Icon";
import LoadingInfo from "./LoadingInfo";
import { sectionFor } from "@/lib/life-sections";

const authClient = createAuthClient();
type Identity = {
  configured: boolean;
  user: { name: string } | null;
  unavailable?: boolean;
};
type SavedChat = { id: string; title: string };

export default function ChatPanel({
  prompt,
  initialTopic = "auto",
  open,
  onClose,
}: {
  prompt: string;
  initialTopic?: Topic;
  open: boolean;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const pressedBackdrop = useRef(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const controller = useRef<AbortController | null>(null);
  const version = useRef(0);
  const pendingRef = useRef(false);
  const untouchedPreset = useRef(Boolean(prompt));
  const appliedInitialTopic = useRef(false);
  const [question, setQuestion] = useState(prompt);
  const [topic, setTopic] = useState<Topic>("auto");
  const [topics, setTopics] = useState<
    { id: Topic; label: string; available: boolean }[]
  >([]);
  const [localPreview, setLocalPreview] = useState(false);
  const [scopeNotice, setScopeNotice] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [identity, setIdentity] = useState<Identity>({
    configured: false,
    user: null,
  });
  const [pending, setPending] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [saveHistory, setSaveHistory] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [saved, setSaved] = useState<SavedChat[]>([]);
  const [showSaved, setShowSaved] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [signingIn, setSigningIn] = useState(false);
  const conversation = useRef<HTMLDivElement>(null);
  const latestTurn = useRef<HTMLDivElement>(null);
  const submittingTurn = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = dialog.current;
    const previous = document.activeElement as HTMLElement | null;
    if (!open) {
      node?.close();
      return;
    }
    node?.showModal();
    input.current?.focus({ preventScroll: true });
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    let active = true;
    fetch("/api/session", { cache: "no-store" })
      .then((r) => r.json())
      .then((data) => {
        if (active) setIdentity(data);
      })
      .catch(() => {});
    fetch("/api/coverage", { cache: "no-store" })
      .then((r) => r.json())
      .then((data) => {
        const parsed = topicCatalogSchema.safeParse(data);
        if (active && parsed.success) {
          setTopics(parsed.data.topics);
          setLocalPreview(parsed.data.local_preview);
          setScopeNotice(parsed.data.scope_notice);
          if (!appliedInitialTopic.current) {
            if (parsed.data.topics.some((item) => item.id === initialTopic && item.available)) setTopic(initialTopic);
            appliedInitialTopic.current = true;
          }
        }
      })
      .catch(() => {});
    return () => {
      active = false;
      node?.close();
      document.body.style.overflow = originalOverflow;
      previous?.focus();
    };
  }, [open, initialTopic]);

  useEffect(() => () => controller.current?.abort(), []);

  useLayoutEffect(() => {
    const container = conversation.current;
    if (!container || !open) return;
    const target = submittingTurn.current ?? latestTurn.current;
    if (!target) {
      container.scrollTop = 0;
      return;
    }
    // Keep the question and start of its answer visible, rather than the answer's end.
    container.scrollTop +=
      target.getBoundingClientRect().top -
      container.getBoundingClientRect().top -
      12;
  }, [turns, pendingQuestion, open]);

  function reset() {
    version.current++;
    controller.current?.abort();
    pendingRef.current = false;
    untouchedPreset.current = false;
    setPending(false);
    setPendingQuestion("");
    setTurns([]);
    setQuestion("");
    setConversationId(null);
    setError("");
    setNote("");
    input.current?.focus({ preventScroll: true });
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (pendingRef.current || !question.trim()) return;
    pendingRef.current = true;
    untouchedPreset.current = false;
    const current = ++version.current;
    const asked = question.trim();
    const abort = new AbortController();
    controller.current = abort;
    setPending(true);
    setPendingQuestion(asked);
    setError("");
    setNote("");
    try {
      // Only this panel's conversation; no browser persistence or other saved chats.
      const selected =
        turns.length > 5 ? [turns[0], ...turns.slice(-4)] : turns;
      const history = saveHistory
        ? []
        : selected.flatMap((t) => [
            { role: "user", content: t.question },
            { role: "assistant", content: answerText(t.result).slice(0, 2000) },
          ]);
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: asked,
          topic,
          history,
          saveHistory,
          conversationId,
        }),
        signal: abort.signal,
      });
      const data = await response.json();
      if (!response.ok)
        throw new Error(data.error ?? "The assistant is unavailable.");
      const result = answerSchema.parse(data.result);
      if (current !== version.current) return;
      setTurns((previous) => [...previous, { question: asked, result }]);
      setQuestion("");
      setConversationId(data.conversationId);
      setNote(
        data.saveError
          ? "Your answer is ready, but this turn could not be saved. Start a new chat before continuing."
          : data.contextOmitted || turns.length > 5
            ? "Some earlier context was omitted to keep this chat small. Please restate any important facts."
            : "",
      );
      if (data.saveError) setSaveHistory(false);
    } catch (cause) {
      if (!abort.signal.aborted && current === version.current)
        setError(cause instanceof Error ? cause.message : "Please try again.");
    } finally {
      if (current === version.current) {
        pendingRef.current = false;
        setPending(false);
        setPendingQuestion("");
        input.current?.focus({ preventScroll: true });
      }
    }
  }

  async function signIn() {
    setError("");
    setSigningIn(true);
    try {
      const result = await authClient.signIn.social({
        provider: "google",
        callbackURL: "/?chat=1",
      });
      if (result.error)
        setError("Google sign-in could not be started. Please try again.");
    } catch {
      setError("Google sign-in is unavailable.");
    } finally {
      setSigningIn(false);
    }
  }

  async function signOut() {
    try {
      const result = await authClient.signOut();
      if (result.error) throw new Error();
      reset();
      setIdentity((i) => ({ ...i, user: null }));
      setSaveHistory(false);
      setSaved([]);
      setShowSaved(false);
    } catch {
      setError("Sign-out could not be completed. Please try again.");
    }
  }

  async function listSaved() {
    const current = version.current;
    try {
      const response = await fetch("/api/history", { cache: "no-store" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error);
      if (current !== version.current) return;
      setSaved(data.conversations);
      setShowSaved(true);
    } catch {
      if (current === version.current) setError("Saved chats are unavailable.");
    }
  }

  async function loadSaved(id: string) {
    reset();
    const current = version.current;
    try {
      const response = await fetch(
        `/api/history?id=${encodeURIComponent(id)}`,
        { cache: "no-store" },
      );
      const data = await response.json();
      if (!response.ok) throw new Error(data.error);
      const loaded: Turn[] = [];
      for (let i = 0; i + 1 < data.messages.length; i += 2)
        loaded.push({
          question: data.messages[i].content,
          result: answerSchema.parse(data.messages[i + 1].answer),
          createdAt: data.messages[i + 1].created_at,
        });
      if (current !== version.current) return;
      setTurns(loaded);
      setTopic(topicSchema.parse(data.messages[0]?.topic ?? "auto"));
      setConversationId(id);
      setSaveHistory(true);
      setShowSaved(false);
      setNote(
        "Saved answers reflect the sources available when they were generated. New questions retrieve fresh evidence.",
      );
    } catch {
      if (current === version.current)
        setError("This chat has expired or could not be loaded.");
    }
  }

  async function deleteSaved(id?: string) {
    if (
      !window.confirm(
        id ? "Delete this saved chat?" : "Delete all your saved chats?",
      )
    )
      return;
    try {
      const response = await fetch(
        `/api/history${id ? `?id=${encodeURIComponent(id)}` : ""}`,
        { method: "DELETE" },
      );
      if (!response.ok) throw new Error();
      if (!id || id === conversationId) reset();
      await listSaved();
    } catch {
      setError("Saved chats could not be deleted.");
    }
  }

  return (
    <dialog
      ref={dialog}
      className={`chat-dialog${fullscreen ? " chat-fullscreen" : ""}`}
      aria-labelledby="chat-title"
      onPointerDown={(event) => {
        const bounds = event.currentTarget.getBoundingClientRect();
        pressedBackdrop.current = event.button === 0 &&
          (event.clientX < bounds.left || event.clientX > bounds.right ||
            event.clientY < bounds.top || event.clientY > bounds.bottom);
      }}
      onPointerUp={(event) => {
        const bounds = event.currentTarget.getBoundingClientRect();
        const outside = event.clientX < bounds.left || event.clientX > bounds.right ||
          event.clientY < bounds.top || event.clientY > bounds.bottom;
        if (pressedBackdrop.current && outside) onClose();
        pressedBackdrop.current = false;
      }}
      onPointerCancel={() => { pressedBackdrop.current = false; }}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className="chat-header">
        <button onClick={onClose} className="icon-button chat-back" aria-label="Back to homepage">
          <Icon name="back" />
        </button>
        <div className="chat-mark">
          <Icon name="scales" />
        </div>
        <div>
          <h2 id="chat-title">NyayaAI</h2>
          <p>Your everyday rights, explained clearly</p>
        </div>
        <button
          onClick={() => setFullscreen((value) => !value)}
          className="icon-button"
          aria-label={fullscreen ? "Exit fullscreen chat" : "Fullscreen chat"}
          aria-pressed={fullscreen}
        >
          <Icon name={fullscreen ? "restore" : "expand"} />
        </button>
      </div>
      <div className="chat-toolbar">
        <label className="topic-picker" htmlFor="topic">
          Topic
          <select
            id="topic"
            value={topic}
            disabled={pending}
            onChange={(event) => {
              const draft = question;
              const preset = untouchedPreset.current;
              reset();
              setQuestion(draft);
              untouchedPreset.current = preset;
              setTopic(topicSchema.parse(event.target.value));
            }}
          >
            <option value="auto">Automatic</option>
            {topics.filter((item) => item.available).map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <button onClick={reset}>
          <Icon name="plus" size={16} /> New question
        </button>
      </div>
      <details className="chat-context">
      <summary>About this chat &amp; source coverage</summary>
      <p className="topic-hint">
        {topic === "auto"
          ? "Sources are matched to your question."
          : localPreview
            ? "Your section helps guide the source search."
            : "Uses the available sources for this topic."}{" "}
        Changing topic starts a new chat.
        {localPreview && " State rules, dates and your circumstances can affect applicability."}
      </p>
      {scopeNotice ? <p className="topic-hint" role="note">{scopeNotice}</p> : null}
      </details>
      <div
        ref={conversation}
        className="chat-scroll"
        role="region"
        tabIndex={0}
        aria-label="Conversation area"
      >
        <div className="identity-bar">
          {identity.user ? (
            <>
              <span>Signed in as {identity.user.name.split(" ")[0]}</span>
              <div>
                <button onClick={listSaved} disabled={pending}>
                  Saved chats
                </button>
                <button onClick={signOut}>Sign out</button>
              </div>
            </>
          ) : (
            <>
              <p>{identity.configured ? "Ask without an account. Sign in to save a chat." : "Ask without an account. Leave out identifying details."}</p>
              {identity.configured ? <button
                className="google-button"
                onClick={signIn}
                disabled={!identity.configured || signingIn}
              >
                <Icon name="google" size={18} /> {signingIn ? "Opening Google…" : "Continue with Google"}
              </button> : null}
              {identity.unavailable ? (
                <small>Account services could not be reached. You can still ask without an account.</small>
              ) : null}
            </>
          )}
        </div>
        {identity.user ? (
          <label className="save-choice">
            <input
              type="checkbox"
              checked={saveHistory}
              disabled={pending}
              onChange={(e) => {
                reset();
                setSaveHistory(e.target.checked);
              }}
            />{" "}
            Save this chat for 7 days{" "}
            <small>
              Changing this starts a new chat. You can delete it sooner.
            </small>
          </label>
        ) : null}
        {showSaved ? (
          <section className="saved-list" aria-label="Saved chats">
            <div>
              <strong>Your saved chats</strong>
              <button onClick={() => setShowSaved(false)}>Close list</button>
            </div>
            {saved.length ? (
              <>
                <p>Each message expires 7 days after it was sent.</p>
                {saved.map((chat) => (
                  <div key={chat.id}>
                    <button onClick={() => loadSaved(chat.id)}>
                      {chat.title}
                    </button>
                    <button
                      onClick={() => deleteSaved(chat.id)}
                      aria-label={`Delete ${chat.title}`}
                    >
                      Delete
                    </button>
                  </div>
                ))}
                <button onClick={() => deleteSaved()}>
                  Delete all saved chats
                </button>
              </>
            ) : (
              <p>No saved chats yet.</p>
            )}
          </section>
        ) : null}
        {!turns.length && !pendingQuestion ? (
          <div className="chat-welcome">
            <span className="eyebrow">LET’S START WITH YOUR SITUATION</span>
            <h3>You don’t need to know the legal words.</h3>
            <p>
              Tell me what happened. I’ll look for relevant information in the
              available official sources and ask when important facts are missing.
            </p>
            <div className="chat-example">
              {sectionFor(topic)?.questions[0].question ?? "I bought a phone that stopped working. The seller won’t help. What should I understand?"}
            </div>
          </div>
        ) : null}
        <div
          role="log"
          aria-label="Conversation"
          aria-live="polite"
          aria-relevant="additions"
        >
          {turns.map((turn, i) => (
            <div
              className="chat-turn"
              key={i}
              ref={i === turns.length - 1 ? latestTurn : null}
            >
              <div className="user-message">
                <span>You</span>
                <p>{turn.question}</p>
              </div>
              <div className="bot-message">
                <span className="bot-label">
                  <Icon name="scales" size={17} /> NyayaAI{" "}
                  {turn.createdAt ? <small>Saved answer</small> : null}
                </span>
                <AnswerView result={turn.result} />
              </div>
            </div>
          ))}
        </div>
        {pendingQuestion ? (
          <div className="chat-turn" ref={submittingTurn}>
            <div className="user-message"><span>You</span><p>{pendingQuestion}</p></div>
            <LoadingInfo key={topic} topic={topic} />
          </div>
        ) : null}
        {note ? (
          <p className="context-note" role="status">
            {note}
          </p>
        ) : null}
        {error ? (
          <p className="chat-error" role="alert">
            {error} Your question is still below; submit again only if you want
            to retry.
          </p>
        ) : null}
      </div>
      <form className="chat-composer" onSubmit={submit}>
        <label htmlFor="question">Your question</label>
        <div className="composer-field">
          <textarea
            id="question"
            ref={input}
            value={question}
            onClick={() => {
              if (untouchedPreset.current) {
                untouchedPreset.current = false;
                setQuestion("");
              }
            }}
            onChange={(e) => {
              untouchedPreset.current = false;
              setQuestion(e.target.value);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing && event.nativeEvent.keyCode !== 229) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
            maxLength={2000}
            rows={2}
            placeholder="Tell me what happened…"
            disabled={pending}
          />
          <button
            type="submit"
            disabled={pending || !question.trim()}
            aria-label="Send question"
          >
            <Icon name="send" size={21} />
          </button>
        </div>
        <p>
          <span className="keyboard-hint">Enter to send · Shift+Enter for a new line. </span>
          Keep identifying details out. Sent to OpenAI · Legal information, not legal advice.
        </p>
      </form>
    </dialog>
  );
}
