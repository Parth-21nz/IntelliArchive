"use client";

import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  Layers,
  Palette,
  Upload,
  X,
} from "lucide-react";
import { Folio } from "./folio";
import { Signal } from "./signal";
import { Studio } from "./studio";
import {
  designs,
  isDesign,
  firstTurn,
  findPassage,
  initialNote,
  notes,
  subjects,
  type Design,
  type Note,
  type Turn,
} from "./study";
import { Filter, NoteList, Reader, Search } from "./controls";

type Dialog = "design" | "upload" | "read" | "history" | "browse";
type View = "library" | "saved" | "chat";

function useWorkspace(initial: Design) {
  const [design, setDesign] = useState(initial);
  const [dialog, setDialog] = useState<Dialog>();
  const [view, setView] = useState<View>(
    initial === "signal" ? "chat" : "library",
  );
  const [library, setLibrary] = useState(notes);
  const [selected, setSelected] = useState(initialNote);
  const [saved, setSaved] = useState([notes[1], notes[5]]);
  const [subject, setSubject] = useState("");
  const [query, setQuery] = useState("");
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([firstTurn]);
  const [history, setHistory] = useState<Turn[]>([firstTurn]);
  const [source, setSource] = useState<Note | undefined>(initialNote);
  const [topic, setTopic] = useState<Note>();
  const [scope, setScope] = useState("");
  const search = useRef<HTMLInputElement>(null);

  function show(next: View, filter = "", layout = design) {
    window.scrollTo(0, 0);
    setDialog(layout === "signal" && next !== "chat" ? "browse" : undefined);
    setQuery("");
    setView(next);
    setSubject(filter);
  }
  function switchTo(id: Design) {
    setDesign(id);
    show(id === "signal" ? "chat" : "library", "", id);
  }
  useEffect(() => {
    function back() {
      const id =
        location.protocol === "file:"
          ? location.hash.slice(1)
          : location.pathname.split("/").filter(Boolean).pop() || "";
      switchTo(isDesign(id) ? id : initial);
    }
    function keys(e: KeyboardEvent) {
      if (e.defaultPrevented || document.querySelector("dialog[open]")) return;
      const editing =
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement ||
        e.target instanceof HTMLSelectElement;
      if (
        !editing &&
        (e.key === "/" || ((e.metaKey || e.ctrlKey) && e.key === "k"))
      ) {
        e.preventDefault();
        if (search.current) search.current.focus();
        else {
          show("library");
          requestAnimationFrame(() => search.current?.focus());
        }
      }
    }
    window.addEventListener("popstate", back);
    window.addEventListener("keydown", keys);
    return () => {
      window.removeEventListener("popstate", back);
      window.removeEventListener("keydown", keys);
    };
  }, [initial, design]);

  const visible = library.filter(
    (note) =>
      (view !== "saved" || saved.includes(note)) &&
      (!subject || note.subject === subject) &&
      (note.title + " " + note.subject + " " + note.body)
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const current = visible.includes(selected) ? selected : visible[0];

  function openNote(note: Note, expand = true) {
    setSelected(note);
    if (expand) setDialog("read");
  }
  function bookmark(note: Note) {
    setSaved((all) =>
      all.includes(note) ? all.filter((n) => n !== note) : [note, ...all],
    );
  }
  function start(note?: Note) {
    show("chat");
    setQuestion("");
    setTurns([]);
    setSource(note);
    setScope(note?.subject || "");
    setTopic(note);
  }
  function ask(value: string) {
    if (!value.trim()) return;
    const turn = findPassage(
      value.trim(),
      topic
        ? [topic]
        : library.filter((note) => !scope || note.subject === scope),
      topic ??
        (source && (!scope || source.subject === scope) ? source : undefined),
    );
    setQuestion("");
    turn.scope = scope;
    turn.topic = topic;
    setSource(turn.note);
    setTurns((all) => [...all, turn]);
    setHistory((all) => [
      turn,
      ...all.filter((x) => x.question !== turn.question),
    ]);
  }
  function resume(turn: Turn) {
    start(turn.topic);
    setScope(turn.scope || "");
    setTurns([turn]);
    setSource(turn.note);
  }

  return {
    design,
    choose(id: Design) {
      window.history.pushState(
        { design: id },
        "",
        (location.protocol === "file:" ? "#" : "/designs/") + id,
      );
      switchTo(id);
    },
    view,
    show,
    dialog,
    setDialog,
    library,
    setLibrary,
    subject,
    setSubject,
    query,
    setQuery,
    visible,
    current,
    selected,
    openNote,
    saved,
    bookmark,
    search,
    turns,
    history,
    resume,
    start,
    source,
    setSource,
    topic,
    setTopic,
    scope,
    setScope,
    ask,
    question,
    setQuestion,
  };
}

export type Desk = ReturnType<typeof useWorkspace>;

export function Preview({ initial }: { initial: Design }) {
  const desk = useWorkspace(initial);
  const Screen = { folio: Folio, signal: Signal, studio: Studio }[desk.design];
  return (
    <div className={"ia-preview ia-" + desk.design}>
      <a
        className="ia-skip"
        href="#study"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("study")?.focus();
        }}
      >
        Skip to content
      </a>
      <Screen desk={desk} />
      {desk.dialog && <Overlay key={desk.dialog} desk={desk} />}
    </div>
  );
}

function ImportNote({ desk: d }: { desk: Desk }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [subject, setSubject] = useState(d.subject || subjects[0]);
  async function read(file: File) {
    if (!/\.(md|txt)$/i.test(file.name) || file.size > 10485760) {
      setError("Choose a Markdown or text file up to 10 MB.");
      return;
    }
    setBusy(true);
    try {
      const body = (await file.text()).trim();
      if (!body) {
        setError("This file is empty. Choose a file with text.");
        return;
      }
      const note: Note = {
        title: file.name.replace(/\.(md|txt)$/i, ""),
        body,
        subject,
        source: file.name,
      };
      d.setLibrary((all) => [note, ...all]);
      d.show("library");
      d.openNote(note);
    } catch {
      setError("Couldn’t read this file. Try another one.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="ia-import">
      <p>
        This preview reads Markdown and text files in this tab. They disappear
        on reload. The full workspace also supports PDFs.
      </p>
      <label>
        Subject
        <select value={subject} onChange={(e) => setSubject(e.target.value)}>
          {subjects.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </label>
      <label className="ia-drop">
        <Upload size={25} />
        {busy ? "Reading…" : "Choose a file"}
        <small>MD or TXT · Up to 10 MB</small>
        <input
          type="file"
          accept=".md,.txt"
          aria-label="Choose a file"
          disabled={busy}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void read(file);
            e.target.value = "";
          }}
        />
      </label>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

function Overlay({ desk: d }: { desk: Desk }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    if (d.dialog === "browse") d.search.current?.focus();
    return () => dialog.close();
  }, [d.dialog, d.search]);
  function close() {
    if (d.design === "signal") {
      if (d.dialog === "read" && d.view !== "chat") d.setDialog("browse");
      else d.show("chat");
    } else d.setDialog(undefined);
  }
  const label = {
    design: "Workspace designs",
    upload: "Upload notes",
    read: "Reading view",
    history: "Chat history",
    browse: d.view === "saved" ? "Bookmarks" : "Library",
  }[d.dialog!];
  return (
    <dialog
      className={"ia-dialog ia-dialog-" + d.dialog}
      ref={ref}
      aria-label={label}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div>
        <div className="ia-dialog-title">
          <h2>{label}</h2>
          <button className="ia-icon" aria-label="Close dialog" onClick={close}>
            <X />
          </button>
        </div>
        {d.dialog === "design" && (
          <div className="ia-options">
            {designs.map(({ id, name, summary }, index) => (
              <button
                key={id}
                className={"ia-option ia-" + id}
                onClick={() => (id === d.design ? close() : d.choose(id))}
              >
                <span className="ia-swatch">
                  {index === 0 ? (
                    <BookOpen />
                  ) : index === 1 ? (
                    <Layers />
                  ) : (
                    <Palette />
                  )}
                </span>
                <span>
                  <strong>{name}</strong>
                  <small>{summary}</small>
                </span>
                {id === d.design ? <Check /> : <ArrowRight />}
              </button>
            ))}
            <p>
              Try the same course notes in each design. Changes stay in this
              preview until you reload.
            </p>
          </div>
        )}
        {d.dialog === "upload" && <ImportNote desk={d} />}
        {d.dialog === "read" && <Reader desk={d} note={d.selected} />}
        {d.dialog === "browse" && (
          <>
            <div className="ia-browse-tools">
              <Search desk={d} />
              <Filter value={d.subject} onChange={d.setSubject} />
            </div>
            <NoteList desk={d} />
          </>
        )}
        {d.dialog === "history" &&
          d.history.map((turn, index) => (
            <button
              className="ia-past"
              key={index}
              onClick={() => d.resume(turn)}
            >
              {turn.question}
              <ArrowRight size={18} />
            </button>
          ))}
      </div>
    </dialog>
  );
}
