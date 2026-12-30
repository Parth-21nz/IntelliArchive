import { useEffect, useRef } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  ChevronRight,
  History,
  Plus,
  ScanText,
  X,
} from "lucide-react";
import { Filter } from "./controls";
import type { Desk } from "./preview";
import { conditions, questions, type Note } from "./study";

export function SignalMark() {
  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 32 32"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.8"
      aria-hidden="true"
    >
      {Array.from({ length: 6 }, (_, i) => (
        <path
          key={i}
          transform={"rotate(" + i * 60 + " 16 16)"}
          d="M12 3h8l-8 13"
        />
      ))}
    </svg>
  );
}

export function Chat({ desk: d }: { desk: Desk }) {
  const stream = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const signal = d.design === "signal";
  useEffect(() => {
    const node = stream.current;
    if (node) node.scrollTop = d.turns.length <= 1 ? 0 : node.scrollHeight;
  }, [d.turns]);
  function cite(note: Note) {
    d.setSource(note);
    if (!signal || window.matchMedia("(max-width: 960px)").matches)
      d.openNote(note);
    else document.getElementById("ia-source")?.focus();
  }
  return (
    <div className="ia-chat">
      {!signal && (
        <div className="ia-chat-head">
          <h1>Study chat</h1>
          <button
            className="ia-icon"
            aria-label="Chat history"
            onClick={() => d.setDialog("history")}
          >
            <History size={19} />
          </button>
          <button onClick={() => d.start()}>
            <Plus size={18} />
            New chat
          </button>
        </div>
      )}
      <div className="ia-stream" ref={stream} aria-live="polite">
        {!d.turns.length && (
          <div className="ia-new">
            <BookOpen size={32} />
            <h2>{d.topic?.title || "Ask your notes"}</h2>
            <p>This preview searches your notes for matching passages.</p>
            {(d.topic ? ["Explain " + d.topic.title] : questions).map((q) => (
              <button key={q} onClick={() => d.ask(q)}>
                {q}
                <ArrowUpRight size={17} />
              </button>
            ))}
          </div>
        )}
        {d.turns.map(({ question, note, explain, passage }, i) => (
          <article key={i} className="ia-turn">
            <h2>{question}</h2>
            <div className="ia-answer">
              <SignalMark /> {explain ? "IntelliArchive" : "Evidence search"}
            </div>
            {note ? (
              <>
                {explain ? (
                  <>
                    <p>
                      All four conditions must hold at the same time for a
                      deadlock to occur.
                      <button
                        className="ia-cite"
                        aria-label="Open source 1"
                        onClick={() => cite(note)}
                      >
                        1
                      </button>
                    </p>
                    <ol>
                      {conditions.map(([title, body]) => (
                        <li key={title}>
                          <strong>{title}</strong>
                          <p>{body}</p>
                        </li>
                      ))}
                    </ol>
                  </>
                ) : (
                  <p>{passage ?? note.body}</p>
                )}
                <button className="ia-citation" onClick={() => cite(note)}>
                  <BookOpen size={16} />
                  <span>
                    {note.subject} · {note.source}
                  </span>
                  <ChevronRight size={15} />
                </button>
              </>
            ) : (
              <p>
                No passage matched that question. Try a term from the note or
                change the subject.
              </p>
            )}
          </article>
        ))}
      </div>
      <form
        className="ia-composer"
        onSubmit={(e) => {
          e.preventDefault();
          d.ask(d.question);
          input.current?.focus();
        }}
      >
        <input
          ref={input}
          value={d.question}
          maxLength={2000}
          aria-label="Ask a question"
          placeholder={d.turns.length ? "Ask a follow-up…" : "Ask a question…"}
          onChange={(e) => d.setQuestion(e.target.value)}
        />
        <div>
          {d.topic ? (
            <button
              className="ia-topic"
              type="button"
              aria-label="Clear note filter"
              onClick={() => {
                d.setTopic(undefined);
                d.setScope("");
              }}
            >
              <span>{d.topic.title}</span>
              <X size={15} />
            </button>
          ) : (
            <Filter value={d.scope} onChange={d.setScope} />
          )}
          <small title="Matches text in the preview notes">
            <ScanText size={15} /> Evidence search
          </small>
          <button
            className="ia-send"
            aria-label="Send question"
            disabled={!d.question.trim()}
          >
            <ArrowUp size={21} />
          </button>
        </div>
      </form>
    </div>
  );
}
