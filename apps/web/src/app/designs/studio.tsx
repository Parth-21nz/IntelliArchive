import { useState, useEffect, useRef } from "react";
import {
  ArrowUpRight,
  Bookmark,
  ChevronRight,
  Clock3,
  House,
  LayoutGrid,
  LibraryBig,
  List,
  Menu,
  MessageCircle,
  MessageSquareText,
  Plus,
  X,
} from "lucide-react";
import { Chat } from "./chat";
import { NoteList, Picker, Search } from "./controls";
import type { Desk } from "./preview";
import { subjects } from "./study";

import { FolderArt } from "./folder-art";

export function Studio({ desk: d }: { desk: Desk }) {
  const [menu, setMenu] = useState(false);
  const [grid, setGrid] = useState(false);
  const closeMenu = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!menu) return;
    closeMenu.current?.focus();
    const media = window.matchMedia("(max-width:960px)");
    const dismiss = () => setMenu(false);
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") dismiss();
    };
    media.addEventListener("change", dismiss);
    window.addEventListener("keydown", key);
    return () => {
      media.removeEventListener("change", dismiss);
      window.removeEventListener("keydown", key);
    };
  }, [menu]);
  const home = d.view === "library" && !d.subject && !d.query;
  return (
    <div className="st-wrap">
      {menu && (
        <button
          className="st-scrim"
          aria-label="Dismiss navigation"
          onClick={() => setMenu(false)}
        />
      )}
      <aside className={menu ? "st-open" : ""} onClick={() => setMenu(false)}>
        <div className="st-brand">
          <svg
            viewBox="0 0 32 32"
            width="32"
            height="32"
            aria-hidden="true"
            fill="var(--action)"
          >
            <rect x="2" y="5" width="7" height="24" rx="2" />
            <rect x="12" y="2" width="7" height="27" rx="2" />
            <rect
              x="20"
              y="8"
              width="7"
              height="22"
              rx="2"
              transform="rotate(-15 20 8)"
            />
          </svg>
          IntelliArchive
          <button
            className="ia-icon st-mobile"
            ref={closeMenu}
            aria-label="Close navigation"
          >
            <X />
          </button>
        </div>
        <nav aria-label="Workspace">
          <button aria-pressed={home} onClick={() => d.show("library")}>
            <House />
            Home
          </button>
          <button
            aria-pressed={d.view === "chat"}
            onClick={() => d.show("chat")}
          >
            <MessageSquareText />
            Study chat
          </button>
          <button
            aria-pressed={d.view === "saved"}
            onClick={() => d.show("saved")}
          >
            <Bookmark />
            Bookmarks <span>{d.saved.length}</span>
          </button>
          <h2>
            <LibraryBig />
            Subjects
          </h2>
          {subjects.map((item, i) => (
            <button
              key={item}
              data-subject={i}
              aria-pressed={d.subject === item}
              onClick={() => d.show("library", item)}
            >
              <i />
              {item}
            </button>
          ))}
          <h2>
            <Clock3 />
            Recent chats
          </h2>
          {d.history.slice(0, 4).map((turn) => (
            <button key={turn.question} onClick={() => d.resume(turn)}>
              <MessageCircle />
              <span>
                {turn.explain ? "Deadlock conditions" : turn.question}
              </span>
            </button>
          ))}
        </nav>
        <Picker desk={d} />
      </aside>
      <main
        className="wrap"
        id="study"
        tabIndex={-1}
        inert={menu}
        data-enter=""
      >
        <header>
          <button
            className="ia-icon st-mobile"
            aria-expanded={menu}
            aria-label="Open navigation"
            onClick={() => setMenu(true)}
          >
            <Menu />
          </button>
          {d.view !== "chat" ? (
            <Search desk={d} />
          ) : (
            <button className="st-back" onClick={() => d.show("library")}>
              <House size={18} /> Study desk
            </button>
          )}
          <button
            className="ia-primary"
            aria-label="Upload notes"
            onClick={() => d.setDialog("upload")}
          >
            <Plus size={19} />
            Upload<span> notes</span>
          </button>
        </header>
        {d.view === "chat" ? (
          <Chat desk={d} />
        ) : (
          <>
            <h1>
              {d.query
                ? "Search results"
                : d.view === "saved"
                  ? "Bookmarks"
                  : d.subject || "Study desk"}
            </h1>
            {home && (
              <div className="st-folders">
                {subjects.map((item, i) => (
                  <button
                    key={item}
                    data-subject={i}
                    onClick={() => d.show("library", item)}
                  >
                    <span className="st-paper" />
                    <span className="st-face">
                      <FolderArt index={i} />
                      <strong>{item}</strong>
                      <span>
                        {d.library.filter((n) => n.subject === item).length}{" "}
                        notes <ArrowUpRight size={19} />
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            )}
            <div className="st-list-title">
              <h2>
                {home ? "All notes" : "Notes"}
                <span>{d.visible.length}</span>
              </h2>
              {!home && (
                <button className="st-home" onClick={() => d.show("library")}>
                  Home
                  <ChevronRight size={15} />
                </button>
              )}
              <div>
                <button
                  aria-label="List view"
                  aria-pressed={!grid}
                  onClick={() => setGrid(false)}
                >
                  <List size={18} />
                </button>
                <button
                  aria-label="Grid view"
                  aria-pressed={grid}
                  onClick={() => setGrid(true)}
                >
                  <LayoutGrid size={17} />
                </button>
              </div>
            </div>
            <NoteList desk={d} grid={grid} />
          </>
        )}
      </main>
    </div>
  );
}
