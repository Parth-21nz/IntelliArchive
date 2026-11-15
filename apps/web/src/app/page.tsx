"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  BookOpen,
  Check,
  CheckCheck,
  ChevronDown,
  ChevronRight,
  Clock3,
  FileText,
  Folder,
  GraduationCap,
  Layers3,
  LoaderCircle,
  MessageSquare,
  Plus,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  X,
  RotateCcw,
  PanelLeftClose,
  Menu,
  ExternalLink,
} from "lucide-react";
import {
  api,
  initializeWorkspace,
  json,
  type Conversation,
  type Document,
  type Message,
  type Source,
  type Workspace,
} from "@/lib/api";

function Modal({
  title,
  onClose,
  children,
  wide = false,
  error,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  error?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className={`modal ${wide ? "wide" : ""}`}
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="modal-heading">
        <h2>{title}</h2>
        <button
          className="icon-button"
          onClick={onClose}
          aria-label="Close dialog"
        >
          <X size={20} />
        </button>
      </div>
      {error && (
        <div className="dialog-error" role="alert">
          {error}
        </div>
      )}
      {children}
    </dialog>
  );
}

const formatSize = (size: number) =>
  size < 1024
    ? `${size} B`
    : size < 1048576
      ? `${Math.round(size / 1024)} KB`
      : `${(size / 1048576).toFixed(1)} MB`;
const prompts = [
  "What are the four conditions for deadlock?",
  "Explain ACID properties with an example",
  "How do TCP and UDP differ?",
];
const colors = ["sage", "peach", "lavender", "blue"];

export default function Home() {
  const [data, setData] = useState<Workspace | null>(null);
  const [tab, setTab] = useState<"library" | "chat">("library");
  const [scope, setScope] = useState("");
  const [search, setSearch] = useState("");
  const [provider, setProvider] = useState("evidence");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [modal, setModal] = useState<"upload" | "subject" | "settings" | null>(
    null,
  );
  const [mobileNav, setMobileNav] = useState(false);
  const [newSubject, setNewSubject] = useState("");
  const [uploadSubject, setUploadSubject] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [question, setQuestion] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [deleting, setDeleting] = useState<Document | null>(null);
  const [viewer, setViewer] = useState<{
    name: string;
    file_type: string;
    documentId: string;
    pages: { page: number; text: string }[];
    page: number;
    excerpt?: string;
  } | null>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [showSources, setShowSources] = useState(false);
  const messageEnd = useRef<HTMLDivElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const mounted = useRef(true);

  const refresh = useCallback(async () => {
    const workspace = await api<Workspace>("/workspace");
    if (mounted.current) setData(workspace);
  }, []);

  useEffect(() => {
    mounted.current = true;
    initializeWorkspace()
      .then((workspace) => {
        if (mounted.current) {
          setData(workspace);
          setProvider(workspace.default_provider);
        }
      })
      .catch((err) => {
        if (mounted.current) setError(err.message);
      });
    return () => {
      mounted.current = false;
    };
  }, []);
  const processing = data?.documents.some(
    (doc) => doc.status === "queued" || doc.status === "processing",
  );
  useEffect(() => {
    if (!processing) return;
    const interval = setInterval(() => {
      refresh().catch((err) => setError(err.message));
    }, 1800);
    return () => clearInterval(interval);
  }, [processing, refresh]);
  useEffect(() => {
    messageEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);
  useEffect(() => {
    if (notice) {
      const timer = setTimeout(() => setNotice(""), 6000);
      return () => clearTimeout(timer);
    }
  }, [notice]);

  async function perform(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy("");
    }
  }
  function changeScope(id: string) {
    setScope(id);
    setConversationId(null);
    setMessages([]);
    setSources([]);
    setShowSources(false);
    setMobileNav(false);
  }
  function newChat() {
    setConversationId(null);
    setMessages([]);
    setSources([]);
    setShowSources(false);
    setQuestion("");
    setTab("chat");
    setMobileNav(false);
  }
  function openUpload() {
    setUploadSubject(scope || data?.subjects[0]?.id || "");
    setFiles([]);
    setModal("upload");
  }
  async function loadConversation(conv: Conversation) {
    await perform("history", async () => {
      const result = await api<{
        subject_id: string | null;
        messages: Message[];
      }>(`/conversations/${conv.id}`);
      setConversationId(conv.id);
      setScope(result.subject_id || "");
      setMessages(result.messages);
      setTab("chat");
      setSources([]);
      setShowSources(false);
      setMobileNav(false);
    });
  }
  async function viewDocument(id: string, page = 1, excerpt?: string) {
    await perform("viewer", async () => {
      const result = await api<{
        name: string;
        file_type: string;
        pages: { page: number; text: string }[];
      }>(`/documents/${id}/pages`);
      setViewer({ ...result, documentId: id, page, excerpt });
    });
  }
  async function sendQuestion(event?: FormEvent, preset?: string) {
    event?.preventDefault();
    const text = (preset || question).trim();
    if (!text || busy) return;
    const pendingId = crypto.randomUUID();
    setTab("chat");
    setQuestion("");
    setMessages((current) => [
      ...current,
      { id: pendingId, role: "user", content: text, sources: [] },
    ]);
    setBusy("chat");
    setError("");
    try {
      const result = await api<{ conversation_id: string; message: Message }>(
        "/chat",
        json({
          question: text,
          subject_id: scope || null,
          conversation_id: conversationId,
          provider,
        }),
      );
      setConversationId(result.conversation_id);
      setMessages((current) => [...current, result.message]);
      setSources(result.message.sources);
      await refresh();
    } catch (err) {
      setMessages((current) =>
        current.filter((message) => message.id !== pendingId),
      );
      setQuestion(text);
      setError(
        err instanceof Error
          ? err.message
          : "The answer could not be completed.",
      );
    } finally {
      setBusy("");
    }
  }
  function renderAnswer(message: Message) {
    return message.content.split(/(\[S\d+\])/g).map((part, index) => {
      const id = part.match(/^\[(S\d+)\]$/)?.[1];
      const source = id && message.sources.find((item) => item.id === id);
      return source ? (
        <button
          key={index}
          className="inline-citation"
          aria-label={`View source ${id}: ${source.name}, page ${source.page}`}
          onClick={() =>
            viewDocument(source.document_id, source.page, source.text)
          }
        >
          {id.slice(1)}
        </button>
      ) : (
        <span key={index}>{part}</span>
      );
    });
  }

  const docs = data?.documents || [];
  const ready = docs.filter((doc) => doc.status === "ready");
  const filtered = docs.filter(
    (doc) =>
      (!scope || doc.subject_id === scope) &&
      `${doc.name} ${doc.subject}`.toLowerCase().includes(search.toLowerCase()),
  );
  const currentSubject = data?.subjects.find(
    (subject) => subject.id === scope,
  )?.name;
  const scopedReady = ready.filter((doc) => !scope || doc.subject_id === scope);
  const semanticReady = scopedReady.filter(
    (doc) =>
      data?.embedding_model !== "none" &&
      doc.embedding_model === data?.embedding_model,
  ).length;
  const needsReindex =
    data?.embedding_model && data.embedding_model !== "none"
      ? scopedReady.length - semanticReady
      : 0;
  const canChat = scopedReady.length > 0;
  const activeProvider = data?.providers.find((item) => item.id === provider);

  return (
    <div className="app-shell">
      {mobileNav && (
        <button
          className="nav-scrim"
          aria-label="Close navigation"
          onClick={() => setMobileNav(false)}
        />
      )}
      <aside className={`sidebar ${mobileNav ? "open" : ""}`}>
        <a className="brand" href="/" aria-label="IntelliArchive home">
          <span className="brand-symbol">
            <Layers3 size={23} strokeWidth={1.7} />
          </span>
          <span>
            intelli<span className="brand-light">archive</span>
            <span className="brand-dot">.</span>
          </span>
        </a>
        <div className="workspace-label">
          <span className="workspace-avatar">
            <GraduationCap size={19} />
          </span>
          <div>
            My study workspace<small>Make room for understanding</small>
          </div>
          <button
            className="mobile-only icon-button"
            onClick={() => setMobileNav(false)}
            aria-label="Close navigation"
          >
            <PanelLeftClose size={18} />
          </button>
        </div>
        <nav className="main-nav" aria-label="Main navigation">
          <button
            className={tab === "library" ? "active" : ""}
            onClick={() => {
              setTab("library");
              setMobileNav(false);
            }}
          >
            <BookOpen size={18} /> My library{" "}
            <span className="count">{docs.length}</span>
          </button>
          <button
            className={tab === "chat" ? "active" : ""}
            onClick={() => {
              setTab("chat");
              setMobileNav(false);
            }}
          >
            <Sparkles size={18} /> Study chat{" "}
            <span className="mini-tag">AI</span>
          </button>
        </nav>
        <div className="nav-section-heading">
          SUBJECTS
          <button
            className="icon-button"
            aria-label="Create subject"
            onClick={() => {
              setNewSubject("");
              setModal("subject");
            }}
            disabled={!!busy || !data}
          >
            <Plus size={16} />
          </button>
        </div>
        <nav className="subject-nav" aria-label="Subjects">
          <button
            className={!scope ? "selected" : ""}
            onClick={() => changeScope("")}
            disabled={!!busy}
          >
            <Layers3 size={16} />
            All notes<span>{docs.length}</span>
          </button>
          {data?.subjects.map((subject, index) => (
            <button
              className={scope === subject.id ? "selected" : ""}
              key={subject.id}
              onClick={() => changeScope(subject.id)}
              disabled={!!busy}
            >
              <span className={`subject-dot ${colors[index % 4]}`} />
              <span className="truncate">{subject.name}</span>
              <span>
                {docs.filter((doc) => doc.subject_id === subject.id).length}
              </span>
            </button>
          ))}
        </nav>
        <div className="nav-section-heading recent-label">
          RECENT CONVERSATIONS
          <button
            className="icon-button"
            onClick={newChat}
            aria-label="New conversation"
            disabled={!!busy}
          >
            <Plus size={16} />
          </button>
        </div>
        <div className="recent-chats">
          {data?.conversations.slice(0, 5).map((conv) => (
            <button
              key={conv.id}
              className={conversationId === conv.id ? "selected" : ""}
              onClick={() => loadConversation(conv)}
              disabled={!!busy}
            >
              <MessageSquare size={15} />
              <span className="truncate">{conv.title}</span>
            </button>
          ))}
          {!data?.conversations.length && (
            <p>
              Your next good question
              <br />
              starts a conversation.
            </p>
          )}
        </div>
        <div className="sidebar-bottom">
          <div className="privacy-note">
            <ShieldCheck size={17} />
            <p>
              Your notes. Your space.
              <small>Stored in this local workspace.</small>
            </p>
          </div>
          <button
            className="settings-button"
            onClick={() => setModal("settings")}
          >
            <Settings2 size={17} /> Models & settings <ChevronRight size={15} />
          </button>
          <div className="profile">
            <span>P</span>
            <div>
              Personal workspace<small>Local edition</small>
            </div>
            <span className="online-dot" />
          </div>
        </div>
      </aside>

      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="mobile-only icon-button"
              aria-label="Open navigation"
              onClick={() => setMobileNav(true)}
            >
              <Menu size={20} />
            </button>
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{tab === "library" ? "My library" : "Study chat"}</strong>
          </div>
          <div className="topbar-right">
            <span className="local-badge">
              <span />
              {data ? "Local workspace" : "Connecting"}
            </span>
            <button
              className="icon-button"
              aria-label="Open settings"
              onClick={() => setModal("settings")}
            >
              <Settings2 size={18} />
            </button>
          </div>
        </header>
        <main
          className={tab === "chat" ? "main-content chat-main" : "main-content"}
        >
          {error && (
            <div className="alert error" role="alert">
              <span>{error}</span>
              <button
                className="text-button"
                onClick={() => {
                  setError("");
                  if (!data)
                    perform("connect", async () => {
                      await refresh();
                    });
                }}
              >
                {" "}
                {data ? "Dismiss" : "Retry"}
              </button>
            </div>
          )}
          {notice && (
            <div className="alert success" role="status">
              <Check size={17} />
              <span>{notice}</span>
              <button
                className="icon-button"
                aria-label="Dismiss notification"
                onClick={() => setNotice("")}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {tab === "library" ? (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">
                    A LITTLE MORE ORGANIZED. A LOT MORE CLEAR.
                  </div>
                  <h1>
                    A home for your bright ideas<span>.</span>
                  </h1>
                  <p>Bring your notes together. Let understanding follow.</p>
                </div>
                <button
                  className="button primary"
                  onClick={openUpload}
                  disabled={!data || !!busy}
                >
                  <Plus size={17} /> Upload notes
                </button>
              </div>
              <section className="welcome-card">
                <div className="welcome-copy">
                  <div className="pill">
                    <Sparkles size={13} /> YOUR NOTES, CONNECTED
                  </div>
                  <h2>
                    Less searching.
                    <br />
                    More <em>“oh, I get it.”</em>
                  </h2>
                  <p>
                    Ask a question, connect a concept, or untangle the tricky
                    part. Every answer starts with your notes.
                  </p>
                  <button
                    className="button dark"
                    onClick={() => setTab("chat")}
                  >
                    Let’s study <ArrowRight size={16} />
                  </button>
                </div>
                <div className="note-illustration" aria-hidden="true">
                  <div className="orbit one" />
                  <div className="orbit two" />
                  <span className="floating-star s1">✦</span>
                  <span className="floating-star s2">✧</span>
                  <div className="paper back-paper">
                    <div />
                    <div />
                    <div />
                  </div>
                  <div className="paper front-paper">
                    <span className="paper-label">a little clarity</span>
                    <div className="paper-title">
                      Ideas worth
                      <br />
                      connecting.
                    </div>
                    <div className="paper-line" />
                    <div className="paper-line short" />
                    <span className="paper-highlight">
                      one question at a time
                    </span>
                    <span className="paper-check">
                      <Check size={22} />
                    </span>
                  </div>
                  <span className="floating-label">
                    <Sparkles size={14} /> From notes to know-how
                  </span>
                </div>
              </section>
              <section className="stats-row" aria-label="Workspace overview">
                <div>
                  <span className="stat-icon sage">
                    <FileText size={19} />
                  </span>
                  <p>
                    <strong>{docs.length.toString().padStart(2, "0")}</strong>
                    <span>Notes in your library</span>
                  </p>
                </div>
                <div>
                  <span className="stat-icon peach">
                    <Folder size={19} />
                  </span>
                  <p>
                    <strong>
                      {(
                        data?.subjects.filter((subject) =>
                          docs.some((doc) => doc.subject_id === subject.id),
                        ).length || 0
                      )
                        .toString()
                        .padStart(2, "0")}
                    </strong>
                    <span>Subjects, sorted</span>
                  </p>
                </div>
                <div>
                  <span className="stat-icon lavender">
                    <MessageSquare size={19} />
                  </span>
                  <p>
                    <strong>
                      {(data?.conversations.length || 0)
                        .toString()
                        .padStart(2, "0")}
                    </strong>
                    <span>Conversations started</span>
                  </p>
                </div>
                <div>
                  <span className="stat-icon blue">
                    <CheckCheck size={19} />
                  </span>
                  <p>
                    <strong>{ready.length.toString().padStart(2, "0")}</strong>
                    <span>Notes ready to explore</span>
                  </p>
                </div>
              </section>
              <section className="library-section">
                <div className="section-heading">
                  <div>
                    <h2>
                      {currentSubject || "Your library"}
                      <span className="heading-count">{filtered.length}</span>
                    </h2>
                    <p>A little knowledge, all in one place.</p>
                  </div>
                  <label className="search-input">
                    <Search size={17} />
                    <input
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Find a note…"
                      aria-label="Search notes"
                    />
                    <kbd>⌕</kbd>
                  </label>
                </div>
                <div className="subject-filters">
                  <button
                    className={!scope ? "selected" : ""}
                    onClick={() => changeScope("")}
                    disabled={!!busy}
                  >
                    All notes
                  </button>
                  {data?.subjects
                    .filter((subject) =>
                      docs.some((doc) => doc.subject_id === subject.id),
                    )
                    .map((subject) => (
                      <button
                        key={subject.id}
                        className={scope === subject.id ? "selected" : ""}
                        onClick={() => changeScope(subject.id)}
                        disabled={!!busy}
                      >
                        {subject.name}
                      </button>
                    ))}
                </div>
                {!data ? (
                  <div className="empty-state">
                    <LoaderCircle className="spin" size={25} />
                    <h3>Making a little room for your notes…</h3>
                    <p>Start the API if this takes longer than expected.</p>
                  </div>
                ) : filtered.length ? (
                  <div className="document-grid">
                    {filtered.map((doc) => (
                      <article className="document-card" key={doc.id}>
                        <div className="document-card-top">
                          <span
                            className={`file-icon ${colors[data.subjects.findIndex((subject) => subject.id === doc.subject_id) % 4]}`}
                          >
                            <FileText size={24} strokeWidth={1.5} />
                            <small>{doc.file_type.toUpperCase()}</small>
                          </span>
                          <span className={`status ${doc.status}`}>
                            {doc.status === "ready" ? (
                              <Check size={12} />
                            ) : doc.status === "failed" ? (
                              <X size={12} />
                            ) : (
                              <LoaderCircle size={12} className="spin" />
                            )}
                            {doc.status === "ready"
                              ? "Ready to study"
                              : doc.status === "queued"
                                ? "Queued"
                                : doc.status === "processing"
                                  ? "Processing"
                                  : "Needs attention"}
                          </span>
                        </div>
                        <button
                          className="document-title"
                          onClick={() => viewDocument(doc.id)}
                          disabled={doc.status !== "ready" || !!busy}
                        >
                          {doc.name
                            .replace(/\.(pdf|txt|md)$/i, "")
                            .replaceAll("-", " ")}
                        </button>
                        <div className="document-meta">
                          {doc.pages
                            ? `${doc.pages} ${doc.file_type === "pdf" ? (doc.pages === 1 ? "page" : "pages") : "text source"} · `
                            : ""}
                          {formatSize(doc.size)}
                        </div>
                        <span className="subject-tag">
                          <span
                            className={`subject-dot ${colors[data.subjects.findIndex((subject) => subject.id === doc.subject_id) % 4]}`}
                          />
                          {doc.subject}
                        </span>
                        {doc.error && (
                          <p className="document-error">{doc.error}</p>
                        )}
                        <div className="document-card-footer">
                          <span>
                            <Clock3 size={12} />
                            {new Date(doc.created_at * 1000).toLocaleDateString(
                              undefined,
                              { day: "numeric", month: "short" },
                            )}
                          </span>
                          <div>
                            {(doc.status === "failed" ||
                              doc.status === "ready") && (
                              <button
                                className="icon-button"
                                aria-label={`${doc.status === "ready" ? "Reindex" : "Retry"} ${doc.name}`}
                                disabled={!!busy}
                                onClick={() =>
                                  perform("retry", async () => {
                                    await api(`/documents/${doc.id}/retry`, {
                                      method: "POST",
                                    });
                                    await refresh();
                                  })
                                }
                              >
                                <RotateCcw size={15} />
                              </button>
                            )}
                            <button
                              className="icon-button"
                              aria-label={`Delete ${doc.name}`}
                              onClick={() => setDeleting(doc)}
                              disabled={!!busy}
                            >
                              <Trash2 size={15} />
                            </button>
                            <button
                              className="icon-button"
                              aria-label={`Read ${doc.name}`}
                              disabled={doc.status !== "ready" || !!busy}
                              onClick={() => viewDocument(doc.id)}
                            >
                              <ArrowRight size={16} />
                            </button>
                          </div>
                        </div>
                      </article>
                    ))}
                    <button
                      className="upload-card"
                      onClick={openUpload}
                      disabled={!!busy}
                    >
                      <span>
                        <Plus size={23} />
                      </span>
                      <strong>A little more knowledge?</strong>
                      <p>Add another note to your library</p>
                      <small>PDF, TXT or Markdown · up to 10 MB</small>
                    </button>
                  </div>
                ) : (
                  <div className="empty-state">
                    <span className="empty-icon">
                      <BookOpen size={28} />
                    </span>
                    <h3>
                      {search
                        ? "No notes found"
                        : "Every great idea starts somewhere."}
                    </h3>
                    <p>
                      {search
                        ? "Try a different name or subject."
                        : "Upload your first notes, or take a look around with our sample study materials."}
                    </p>
                    {!search && (
                      <div className="empty-actions">
                        <button className="button primary" onClick={openUpload}>
                          <Upload size={16} /> Upload your notes
                        </button>
                        <button
                          className="button secondary"
                          disabled={!!busy}
                          onClick={() =>
                            perform("sample", async () => {
                              await api("/sample", { method: "POST" });
                              await refresh();
                              setNotice(
                                "Sample notes added. They’ll be ready as soon as the document worker processes them.",
                              );
                            })
                          }
                        >
                          {busy === "sample" ? (
                            <LoaderCircle className="spin" size={16} />
                          ) : (
                            <Sparkles size={16} />
                          )}{" "}
                          Explore sample notes
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </section>
              <footer className="library-footer">
                <ShieldCheck size={14} />
                <span>
                  Grounded in your notes. Linked to the source. Made for your
                  next “aha.”
                </span>
                <span className="footer-mark">keep being curious ↗</span>
              </footer>
            </>
          ) : (
            <div className={`chat-layout ${showSources ? "with-sources" : ""}`}>
              <section className="chat-workspace">
                <div className="chat-heading">
                  <div>
                    <span className="eyebrow">THINK OUT LOUD</span>
                    <h1>
                      Your study companion<span>.</span>
                    </h1>
                    <p>
                      {currentSubject
                        ? `Exploring ${currentSubject}`
                        : "Connecting ideas across your library"}
                    </p>
                  </div>
                  <button
                    className="button secondary compact"
                    onClick={newChat}
                    disabled={!!busy}
                  >
                    <Plus size={16} /> New chat
                  </button>
                </div>
                <div className="chat-scope">
                  <span>
                    <Layers3 size={15} />
                    {currentSubject || "All notes"}
                    <small>{scopedReady.length} ready</small>
                  </span>
                  <button
                    className="text-button"
                    onClick={() => setTab("library")}
                  >
                    Manage notes <ArrowRight size={13} />
                  </button>
                </div>
                <p className="help-text retrieval-info" role="status">
                  {semanticReady > 0
                    ? `Search available: keyword + semantic · ${semanticReady}/${scopedReady.length} notes indexed for the selected embedding model.`
                    : "Search available: keyword only."}
                  {needsReindex > 0 &&
                    ` Reindex ${needsReindex} ${needsReindex === 1 ? "note" : "notes"} from the library to add semantic search.`}
                  {data?.embedding_model === "none" &&
                    " Semantic search is disabled in the server configuration."}
                </p>
                <div
                  className="messages"
                  aria-live="polite"
                  aria-busy={busy === "chat"}
                >
                  {!messages.length && (
                    <div className="chat-empty">
                      <span className="chat-spark">
                        <Sparkles size={29} strokeWidth={1.4} />
                      </span>
                      <h2>What’s on your mind?</h2>
                      <p>
                        {canChat
                          ? "Big questions. Small confusions. Start anywhere.\nWe’ll find the answers in your notes, together."
                          : "Add a few notes to start connecting the dots.\nYour sources will be one click away."}
                      </p>
                      <div className="prompt-cards">
                        {(scope
                          ? [
                              "Summarize the main ideas in these notes",
                              "Explain the most important concepts",
                              "What should I focus on for revision?",
                            ]
                          : prompts
                        ).map((prompt, i) => (
                          <button
                            key={prompt}
                            disabled={!canChat || !!busy}
                            onClick={() => sendQuestion(undefined, prompt)}
                          >
                            <span className={`prompt-icon ${colors[i]}`}>
                              {i === 0 ? (
                                <BookOpen size={17} />
                              ) : i === 1 ? (
                                <Sparkles size={17} />
                              ) : (
                                <MessageSquare size={17} />
                              )}
                            </span>
                            {prompt}
                            <ArrowUp size={15} />
                          </button>
                        ))}
                      </div>
                      {!canChat && (
                        <button
                          className="button primary"
                          onClick={openUpload}
                          disabled={!data}
                        >
                          <Upload size={16} /> Upload notes
                        </button>
                      )}
                    </div>
                  )}
                  {messages.map((message) => (
                    <article
                      className={`message ${message.role}`}
                      key={message.id}
                    >
                      {message.role === "assistant" && (
                        <div className="assistant-avatar">
                          <Sparkles size={17} />
                        </div>
                      )}
                      <div className="message-body">
                        {message.role === "assistant" && (
                          <div className="message-author">
                            IntelliArchive{" "}
                            <span>
                              {data?.providers.find(
                                (p) => p.id === message.provider,
                              )?.name || message.provider}
                            </span>
                          </div>
                        )}
                        <div className="message-content">
                          {message.role === "assistant"
                            ? renderAnswer(message)
                            : message.content}
                        </div>
                        {message.sources.length > 0 && (
                          <button
                            className="source-toggle"
                            onClick={() => {
                              setSources(message.sources);
                              setShowSources(true);
                            }}
                          >
                            <Layers3 size={14} />
                            {message.sources.length}{" "}
                            {message.sources.length === 1
                              ? "source"
                              : "sources"}
                            <ChevronRight size={14} />
                          </button>
                        )}
                        {message.role === "assistant" && (
                          <div className="message-meta">
                            <ShieldCheck size={12} /> Linked to your notes
                            {message.latency_ms !== undefined && (
                              <span>
                                {" "}
                                · {(message.latency_ms / 1000).toFixed(1)}s
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                    </article>
                  ))}
                  {busy === "chat" && (
                    <div className="message assistant">
                      <div className="assistant-avatar">
                        <Sparkles size={17} />
                      </div>
                      <div className="thinking">
                        <span />
                        <span />
                        <span /> Finding the thread in your notes…
                      </div>
                    </div>
                  )}
                  <div ref={messageEnd} />
                </div>
                <div className="composer-wrap">
                  <form className="composer" onSubmit={sendQuestion}>
                    <textarea
                      aria-label="Ask a question about your notes"
                      placeholder={
                        canChat
                          ? "Ask anything about your notes…"
                          : "Upload your notes to begin…"
                      }
                      value={question}
                      onChange={(event) => setQuestion(event.target.value)}
                      disabled={!canChat || !!busy}
                      maxLength={2000}
                      rows={2}
                      onKeyDown={(event) => {
                        if (
                          event.key === "Enter" &&
                          !event.shiftKey &&
                          !event.nativeEvent.isComposing
                        ) {
                          event.preventDefault();
                          sendQuestion();
                        }
                      }}
                    />
                    <div className="composer-bottom">
                      <label className="provider-select">
                        <Sparkles size={13} />
                        <select
                          aria-label="AI provider"
                          value={provider}
                          onChange={(event) => setProvider(event.target.value)}
                          disabled={!!busy}
                        >
                          {data?.providers.map((item) => (
                            <option
                              key={item.id}
                              value={item.id}
                              disabled={!item.available}
                            >
                              {item.name}
                              {!item.available ? " · not configured" : ""}
                            </option>
                          ))}
                        </select>
                        <ChevronDown size={13} />
                      </label>
                      <button
                        className="send-button"
                        type="submit"
                        aria-label="Send question"
                        disabled={!canChat || !question.trim() || !!busy}
                      >
                        {busy === "chat" ? (
                          <LoaderCircle className="spin" size={18} />
                        ) : (
                          <ArrowUp size={19} />
                        )}
                      </button>
                    </div>
                  </form>
                  <p className="composer-footnote">
                    {provider === "evidence"
                      ? "Evidence mode returns source passages. Choose a configured AI model for explanations."
                      : `Relevant passages and recent chat context are sent to ${activeProvider?.name || provider}. Always check the sources.`}
                  </p>
                </div>
              </section>
              {showSources && (
                <aside className="sources-panel">
                  <div className="sources-heading">
                    <div>
                      <h3>The story behind the answer</h3>
                      <p>Follow the idea back to your notes.</p>
                    </div>
                    <button
                      className="icon-button"
                      aria-label="Close sources"
                      onClick={() => setShowSources(false)}
                    >
                      <X size={18} />
                    </button>
                  </div>
                  {sources.map((source) => (
                    <button
                      className="source-card"
                      key={source.id}
                      onClick={() =>
                        viewDocument(
                          source.document_id,
                          source.page,
                          source.text,
                        )
                      }
                    >
                      <div>
                        <span className="source-number">
                          {source.id.slice(1)}
                        </span>
                        <FileText size={16} />
                        <strong>{source.name}</strong>
                      </div>
                      <p>
                        {source.text.slice(0, 260)}
                        {source.text.length > 260 ? "…" : ""}
                      </p>
                      <small>
                        Page {source.page}
                        <span>
                          Open source <ArrowRight size={13} />
                        </span>
                      </small>
                    </button>
                  ))}
                </aside>
              )}
            </div>
          )}
        </main>
      </div>

      {modal === "subject" && (
        <Modal
          error={error}
          title="Make a little space"
          onClose={() => setModal(null)}
        >
          <p className="modal-description">
            Give your subject a home. You can add notes to it as you go.
          </p>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              perform("subject", async () => {
                const subject = await api<{ id: string }>(
                  "/subjects",
                  json({ name: newSubject }),
                );
                await refresh();
                changeScope(subject.id);
                setModal(null);
                setNotice("Your new subject is ready.");
              });
            }}
          >
            <label className="field-label">
              Subject name
              <input
                autoFocus
                required
                maxLength={60}
                value={newSubject}
                onChange={(event) => setNewSubject(event.target.value)}
                placeholder="e.g. Machine Learning"
              />
            </label>
            <button
              className="button primary full"
              disabled={!!busy || !newSubject.trim()}
            >
              Create subject <Plus size={16} />
            </button>
          </form>
        </Modal>
      )}
      {modal === "upload" && (
        <Modal
          error={error}
          title="Add to your understanding"
          onClose={() => {
            if (busy !== "upload") setModal(null);
          }}
        >
          <p className="modal-description">
            Your notes are the starting point. We’ll keep the sources close.
          </p>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              perform("upload", async () => {
                let added = 0;
                let reused = 0;
                try {
                  for (const file of files) {
                    const form = new FormData();
                    form.append("file", file);
                    form.append("subject_id", uploadSubject);
                    const result = await api<{ duplicate: boolean }>(
                      "/documents",
                      {
                        method: "POST",
                        body: form,
                      },
                    );
                    if (result.duplicate) reused++;
                    else added++;
                  }
                  setModal(null);
                  setNotice(
                    [
                      added
                        ? `${added} new ${added === 1 ? "note queued" : "notes queued"} for processing.`
                        : "",
                      reused
                        ? `${reused} ${reused === 1 ? "duplicate skipped" : "duplicates skipped"}; existing notes in this subject were reused.`
                        : "",
                    ]
                      .filter(Boolean)
                      .join(" "),
                  );
                } finally {
                  await refresh();
                }
              });
            }}
          >
            <label className="field-label">
              Save to subject
              <select
                value={uploadSubject}
                required
                onChange={(event) => setUploadSubject(event.target.value)}
              >
                {data?.subjects.map((subject) => (
                  <option key={subject.id} value={subject.id}>
                    {subject.name}
                  </option>
                ))}
              </select>
            </label>
            <div
              className={`dropzone ${dragging ? "dragging" : ""}`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                setFiles(Array.from(event.dataTransfer.files));
              }}
            >
              <span className="upload-icon">
                <Upload size={26} />
              </span>
              <strong>Drop your notes right here</strong>
              <p>
                or{" "}
                <button
                  type="button"
                  className="text-button"
                  onClick={() => fileInput.current?.click()}
                >
                  browse files
                </button>
              </p>
              <small>
                PDF, TXT or Markdown · up to 10 MB each
                <br />
                PDFs need selectable text. Handwriting comes later.
                <br />
                Identical files in the same workspace and subject are reused.
              </small>
              <input
                ref={fileInput}
                type="file"
                accept=".pdf,.txt,.md"
                multiple
                className="visually-hidden"
                aria-label="Select notes to upload"
                onChange={(event) =>
                  setFiles(Array.from(event.target.files || []))
                }
              />
            </div>
            {files.map((file, index) => (
              <div className="upload-file" key={`${file.name}-${index}`}>
                <FileText size={18} />
                <span>
                  {file.name}
                  <small>{formatSize(file.size)}</small>
                </span>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Remove ${file.name}`}
                  onClick={() =>
                    setFiles((current) => current.filter((_, i) => i !== index))
                  }
                >
                  <X size={15} />
                </button>
              </div>
            ))}
            <button
              className="button primary full"
              disabled={!!busy || !files.length || !uploadSubject}
            >
              {busy === "upload" ? (
                <LoaderCircle className="spin" size={17} />
              ) : (
                <Upload size={17} />
              )}{" "}
              Upload{" "}
              {files.length
                ? `${files.length} ${files.length === 1 ? "note" : "notes"}`
                : "notes"}
            </button>
            {processing && (
              <p className="help-text">
                Queued notes need the document worker running.
              </p>
            )}
          </form>
        </Modal>
      )}
      {modal === "settings" && (
        <Modal
          error={error}
          title="A model that works for you"
          onClose={() => setModal(null)}
          wide
        >
          <p className="modal-description">
            Switch between configured providers in Study chat. Your keys stay on
            the server; they’re never stored in the browser.
          </p>
          <div className="settings-notice">
            <ShieldCheck size={19} />
            <p>
              This is a local, browser-specific workspace. Keep the same browser
              to retain access. Account sign-in and cloud storage are planned
              for the next stage.
            </p>
          </div>
          <div className="provider-grid">
            {data?.providers.map((item) => (
              <div
                className={`provider-card ${item.id === provider ? "chosen" : ""}`}
                key={item.id}
              >
                <div>
                  <strong>{item.name}</strong>
                  <span
                    className={item.available ? "configured" : "unconfigured"}
                  >
                    {item.available ? "Available" : "Key needed"}
                  </span>
                </div>
                <small>{item.model || "Set endpoint and model"}</small>
                <button
                  className="text-button"
                  disabled={!item.available || !!busy}
                  onClick={() => {
                    setProvider(item.id);
                    setNotice(`${item.name} selected for your next question.`);
                  }}
                >
                  {item.id === provider ? (
                    <>
                      <Check size={13} /> Selected
                    </>
                  ) : (
                    <>
                      Use this model <ArrowRight size={13} />
                    </>
                  )}
                </button>
              </div>
            ))}
          </div>
          <p className="help-text">
            Configure providers in apps/api/.env and restart the API and worker.
            Gemini uses GEMINI_API_KEY. Embeddings:{" "}
            {data?.embedding_model || "none"}. A configured key does not verify
            billing or model access.
          </p>
        </Modal>
      )}
      {deleting && (
        <Modal
          error={error}
          title="Remove this note?"
          onClose={() => setDeleting(null)}
        >
          <p className="modal-description">
            <strong>{deleting.name}</strong> will be removed along with its
            indexed passages and saved source excerpts. Existing chat answer
            text remains.
          </p>
          <div className="modal-actions">
            <button
              className="button secondary"
              onClick={() => setDeleting(null)}
            >
              Keep note
            </button>
            <button
              className="button danger"
              disabled={!!busy}
              onClick={() =>
                perform("delete", async () => {
                  await api(`/documents/${deleting.id}`, { method: "DELETE" });
                  setDeleting(null);
                  setSources([]);
                  setShowSources(false);
                  if (conversationId) {
                    const updated = await api<{ messages: Message[] }>(
                      `/conversations/${conversationId}`,
                    );
                    setMessages(updated.messages);
                  }
                  await refresh();
                  setNotice("Note removed from your library and retrieval.");
                })
              }
            >
              <Trash2 size={15} /> Remove note
            </button>
          </div>
        </Modal>
      )}
      {viewer && (
        <Modal
          error={error}
          title={viewer.name}
          onClose={() => setViewer(null)}
          wide
        >
          <div className="viewer-toolbar">
            <span>
              {viewer.file_type === "pdf" ? "Original PDF page" : "Text source"}{" "}
              {viewer.page} of {viewer.pages.length || 1}
            </span>
            <div>
              <button
                className="icon-button"
                aria-label="Previous page"
                disabled={viewer.page <= 1}
                onClick={() =>
                  setViewer({
                    ...viewer,
                    page: viewer.page - 1,
                    excerpt: undefined,
                  })
                }
              >
                <ArrowLeft size={17} />
              </button>
              <button
                className="icon-button"
                aria-label="Next page"
                disabled={viewer.page >= viewer.pages.length}
                onClick={() =>
                  setViewer({
                    ...viewer,
                    page: viewer.page + 1,
                    excerpt: undefined,
                  })
                }
              >
                <ArrowRight size={17} />
              </button>
              <a
                className="button secondary compact"
                href={`/api/documents/${viewer.documentId}/file`}
                target="_blank"
                rel="noreferrer"
              >
                <ArrowDownToLine size={14} /> Original{" "}
                <ExternalLink size={12} />
              </a>
            </div>
          </div>
          {viewer.excerpt && (
            <div className="cited-passage">
              <span>
                <Layers3 size={14} /> CITED PASSAGE
              </span>
              <p>{viewer.excerpt}</p>
            </div>
          )}
          <pre className="page-text">
            {viewer.pages.find((page) => page.page === viewer.page)?.text ||
              "No extractable text on this page."}
          </pre>
          <p className="help-text">
            Text extracted from your notes. Tables, equations, and layout may
            differ from the original.
          </p>
        </Modal>
      )}
    </div>
  );
}
