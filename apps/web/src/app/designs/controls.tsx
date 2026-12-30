import {
  ArrowRight,
  Bookmark,
  BookOpenText,
  ChevronDown,
  Cpu,
  Database,
  FileText,
  Maximize2,
  MessageCircle,
  Network,
  Palette,
  Search as SearchIcon,
  X,
} from "lucide-react";
import type { Desk } from "./preview";
import { designs, subjects, type Note } from "./study";

export function Picker({ desk: d }: { desk: Desk }) {
  return (
    <button
      className="ia-picker"
      aria-label="Compare workspace designs"
      title="Switch design"
      onClick={() => d.setDialog("design")}
    >
      <Palette size={17} />
      <span>{designs.find((x) => x.id === d.design)!.name}</span>
      <ChevronDown size={15} />
    </button>
  );
}

export function Search({ desk: d }: { desk: Desk }) {
  return (
    <div className="ia-search">
      <SearchIcon size={18} />
      <input
        ref={d.search}
        aria-label="Search notes"
        placeholder="Search notes"
        value={d.query}
        onChange={(e) => d.setQuery(e.target.value)}
      />
      {d.query ? (
        <button
          className="ia-icon"
          aria-label="Clear search"
          onClick={() => {
            d.setQuery("");
            d.search.current?.focus();
          }}
        >
          <X size={17} />
        </button>
      ) : (
        <kbd>/</kbd>
      )}
    </div>
  );
}

export function Filter({
  value,
  onChange,
  items = subjects,
  label = "All subjects",
}: {
  value: string;
  onChange: (subject: string) => void;
  items?: string[];
  label?: string;
}) {
  return (
    <label className="ia-select">
      <span>{value || label}</span>
      <ChevronDown size={15} />
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">{label}</option>
        {items.map((item) => (
          <option key={item}>{item}</option>
        ))}
      </select>
    </label>
  );
}

export function Save({ desk: d, note }: { desk: Desk; note: Note }) {
  const saved = d.saved.includes(note);
  return (
    <button
      className="ia-icon ia-save"
      aria-pressed={saved}
      aria-label={(saved ? "Remove bookmark for " : "Bookmark ") + note.title}
      onClick={() => d.bookmark(note)}
    >
      <Bookmark size={18} fill={saved ? "currentColor" : "none"} />
    </button>
  );
}

export function NoteList({
  desk: d,
  grid = false,
}: {
  desk: Desk;
  grid?: boolean;
}) {
  if (!d.visible.length)
    return (
      <div className="ia-empty" role="status">
        <BookOpenText />
        <b>{d.query || d.subject ? "No matching notes" : "No bookmarks yet"}</b>
        <button onClick={() => d.show("library")}>
          Show all notes <ArrowRight size={16} />
        </button>
      </div>
    );
  const folio = d.design === "folio";
  return (
    <div className={"ia-notes" + (grid ? " ia-grid" : "")}>
      {d.visible.map((note, index) => {
        const subject = subjects.indexOf(note.subject);
        const Icon = folio ? [Cpu, Database, Network][subject] : FileText;
        return (
          <div
            key={index}
            data-subject={subject}
            className={
              "ia-note" + (folio && d.current === note ? " ia-picked" : "")
            }
          >
            <button
              className="ia-note-link"
              onClick={() =>
                d.openNote(
                  note,
                  !folio || window.matchMedia("(max-width: 820px)").matches,
                )
              }
            >
              <span className="ia-mini">
                <Icon size={folio ? 16 : 20} />
              </span>
              <span className="ia-name">{note.title}</span>
              <span className="ia-subject">{note.subject}</span>
              <span className="ia-unit">{note.source}</span>
            </button>
            <Save desk={d} note={note} />
            {folio && (
              <button
                className="ia-icon ia-open"
                aria-label={"Read " + note.title}
                onClick={() => d.openNote(note)}
              >
                <ArrowRight size={17} />
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function Reader({
  desk: d,
  note,
  inline = false,
}: {
  desk: Desk;
  note: Note;
  inline?: boolean;
}) {
  return (
    <article className="ia-reader">
      <div className="ia-reader-tools">
        <BookOpenText size={18} /> {inline ? "Reading pane" : note.subject}
        <Save desk={d} note={note} />
        {inline && (
          <button
            className="ia-icon"
            aria-label="Expand reading pane"
            onClick={() => d.openNote(note)}
          >
            <Maximize2 size={17} />
          </button>
        )}
      </div>
      <div className="ia-readable" key={note.title}>
        <small>
          {inline && note.subject + "  /  "}
          {note.source}
        </small>
        <h2>{note.title}</h2>
        <p>{note.body}</p>
      </div>
      <button className="ia-primary" onClick={() => d.start(note)}>
        <MessageCircle size={17} />
        Ask about this note
      </button>
    </article>
  );
}
