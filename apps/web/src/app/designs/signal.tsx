import { useEffect, useRef } from "react";
import {
  BookOpen,
  Bookmark,
  FileText,
  History,
  Maximize2,
  MessageSquareText,
  Plus,
  Upload,
  LibraryBig,
  ChevronRight,
} from "lucide-react";
import { Chat, SignalMark } from "./chat";
import { Picker, Save } from "./controls";
import { initialNote } from "./study";
import type { Desk } from "./preview";

function WaitCycle() {
  return (
    <svg
      className="sg-cycle"
      viewBox="0 0 368 168"
      role="img"
      aria-label="Circular wait. Process one holds resource A and waits for B, while process two holds B and waits for A."
    >
      <defs>
        <pattern
          id="sg-dots"
          width="12"
          height="12"
          patternUnits="userSpaceOnUse"
        >
          <circle cx="6" cy="6" r=".9" fill="#93c9b4" opacity=".25" />
        </pattern>
        <marker
          id="sg-arrow"
          markerWidth="6"
          markerHeight="7"
          refX="5"
          refY="3"
          orient="auto"
        >
          <path
            d="M0 0 5 3 0 6"
            fill="none"
            stroke="#b0ebc9"
            strokeWidth="1.2"
          />
        </marker>
      </defs>
      <rect width="368" height="168" fill="url(#sg-dots)" />
      <g
        stroke="#b0ebc9"
        strokeWidth="1.4"
        fill="none"
        markerEnd="url(#sg-arrow)"
      >
        <path d="M85 40H278" />
        <path d="M282 128H89" />
        <path d="M304 61V104" strokeDasharray="4 3" />
        <path d="M64 107V64" strokeDasharray="4 3" />
      </g>
      <g stroke="#8fdfb9" fill="#253b33">
        <circle cx="64" cy="40" r="21" />
        <circle cx="304" cy="128" r="21" />
      </g>
      <g fill="#a6d3be">
        <rect x="284" y="20" width="40" height="40" rx="5" />
        <rect x="44" y="108" width="40" height="40" rx="5" />
      </g>
      <g textAnchor="middle" fontSize="15" fontWeight="500" fill="#cbf8de">
        <text x="64" y="45">
          P1
        </text>
        <text x="304" y="133">
          P2
        </text>
        <text fill="#161c1a" x="304" y="45">
          A
        </text>
        <text fill="#161c1a" x="64" y="133">
          B
        </text>
      </g>
      <g fill="#c0cdc5" textAnchor="middle" fontSize="13">
        <text x="184" y="32">
          holds
        </text>
        <text x="184" y="146">
          holds
        </text>
        <text x="103" y="88">
          waits for
        </text>
        <text x="265" y="88">
          waits for
        </text>
      </g>
    </svg>
  );
}

function Source({ desk: d }: { desk: Desk }) {
  const note = d.source;
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (panel.current) panel.current.scrollTop = 0;
  }, [note]);
  return (
    <aside
      className="sg-source"
      ref={panel}
      tabIndex={-1}
      id="ia-source"
      aria-label="Source viewer"
    >
      <div className="sg-tools">
        <BookOpen size={18} /> Source viewer
        {note && (
          <>
            <Save desk={d} note={note} />
            <button
              className="ia-icon"
              aria-label="Expand source"
              onClick={() => d.openNote(note)}
            >
              <Maximize2 size={16} />
            </button>
          </>
        )}
      </div>
      {note ? (
        <div className="sg-paper" key={note.title}>
          <small>
            <FileText size={15} />
            {note.subject}
            <ChevronRight size={14} />
            {note.source}
          </small>
          <h2>{note.title}</h2>
          {note === initialNote ? (
            <>
              <WaitCycle />
              <p>
                {note.body.split(". ")[0]}.{" "}
                <mark>{note.body.split(". ")[1]}.</mark>{" "}
                {note.body.split(". ").slice(2).join(". ")}
              </p>
            </>
          ) : (
            <p>{note.body}</p>
          )}
        </div>
      ) : (
        <p>Select a citation in chat to read the original passage here.</p>
      )}
    </aside>
  );
}

export function Signal({ desk: d }: { desk: Desk }) {
  function browse(saved = false) {
    d.show(saved ? "saved" : "library");
  }
  return (
    <div className="sg-wrap">
      <header>
        <div className="sg-logo">
          <SignalMark />
        </div>
        <b>IntelliArchive</b>
        <span className="sg-slash">/</span>
        <h1>Study chat</h1>
        <Picker desk={d} />
        <button
          className="sg-new"
          aria-label="New chat"
          onClick={() => d.start()}
        >
          <Plus size={17} />
          <span>New chat</span>
        </button>
      </header>
      <nav aria-label="Workspace">
        <button aria-label="Library" title="Library" onClick={() => browse()}>
          <LibraryBig />
        </button>
        <button
          aria-label="Study chat"
          title="Study chat"
          aria-current="page"
          onClick={() =>
            document
              .querySelector<HTMLInputElement>(".ia-composer input")
              ?.focus()
          }
        >
          <MessageSquareText />
        </button>
        <button
          aria-label="Bookmarks"
          title="Bookmarks"
          onClick={() => browse(true)}
        >
          <Bookmark />
        </button>
        <button
          aria-label="Chat history"
          title="Chat history"
          onClick={() => d.setDialog("history")}
        >
          <History />
        </button>
        <button
          aria-label="Upload notes"
          title="Upload notes"
          onClick={() => d.setDialog("upload")}
        >
          <Upload />
        </button>
      </nav>
      <main className="wrap" id="study" tabIndex={-1} data-enter="">
        <Chat desk={d} />
        <Source desk={d} />
      </main>
    </div>
  );
}
