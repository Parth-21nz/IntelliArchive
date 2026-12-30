import { Plus } from "lucide-react";
import { Filter, NoteList, Picker, Reader, Search } from "./controls";
import { Chat } from "./chat";
import type { Desk } from "./preview";
import { subjects } from "./study";

export function Folio({ desk: d }: { desk: Desk }) {
  const count = d.view === "saved" ? d.saved.length : d.library.length;
  const courses =
    d.view === "saved"
      ? new Set(d.saved.map((n) => n.subject)).size
      : subjects.length;
  return (
    <div className="wrap fo-wrap">
      <header>
        <button className="fo-brand" onClick={() => d.show("library")}>
          <svg
            width="37"
            height="35"
            viewBox="0 0 40 34"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M19 30Q12 25 1 26V7l3 1v15q9 1 15 7ZM19 28Q14 23 6 21V4l4 2v12q6 4 9 10ZM19 26q-2-5-7-9V1q7 4 7 11Z" />
            <path d="M21 30q7-5 18-4V7l-3 1v15q-9 1-15 7ZM21 28q5-5 13-7V4l-4 2v12q-6 4-9 10ZM21 26q2-5 7-9V1q-7 4-7 11Z" />
          </svg>
          IntelliArchive
        </button>
        <nav aria-label="Workspace">
          {(["library", "saved", "chat"] as const).map((view, i) => (
            <button
              key={view}
              aria-pressed={d.view === view}
              onClick={() => d.show(view)}
            >
              {["Library", "Bookmarks", "Study chat"][i]}
            </button>
          ))}
        </nav>
        <Picker desk={d} />
        <button
          className="ia-primary"
          aria-label="Upload notes"
          onClick={() => d.setDialog("upload")}
        >
          <Plus size={18} />
          <span>Upload notes</span>
        </button>
      </header>
      <main id="study" tabIndex={-1} data-enter="">
        {d.view === "chat" ? (
          <Chat desk={d} />
        ) : (
          <>
            <div className="fo-mast">
              <div>
                <h1>{d.view === "saved" ? "Bookmarks" : "My library"}</h1>
                <p>
                  {count} {d.view === "saved" && "saved "}
                  {count === 1 ? "note" : "notes"} <span>·</span> {courses}{" "}
                  {courses === 1 ? "subject" : "subjects"}
                </p>
              </div>
              <div className="fo-campus" aria-hidden="true" />
            </div>
            <div className="fo-spread">
              <div className="fo-index">
                <div className="fo-tools">
                  <Search desk={d} />
                  <Filter value={d.subject} onChange={d.setSubject} />
                </div>
                <NoteList desk={d} />
              </div>
              {d.current && <Reader desk={d} note={d.current} inline />}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
