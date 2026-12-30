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
  Activity,
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  BookOpen,
  Check,
  MoreHorizontal,
  Bookmark,
  ArrowUpRight,
  House,
  LayoutGrid,
  List,
  MessageSquareText,
  ChevronDown,
  ChevronRight,
  FileText,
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
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  FolderPlus,
  SquarePen,
  ExternalLink,
} from "lucide-react";
import {
  api,
  downloadOriginal,
  initializeWorkspace,
  json,
  providerChoices,
  type KeySource,
  type Conversation,
  type Document,
  type Message,
  type Source,
  type Workspace,
} from "@/lib/api";
import { AuthGate } from "@/components/auth-gate";
import { ThemeToggle } from "@/components/theme-provider";
import { ProviderSettings } from "@/components/provider-settings";
import { PerformancePanel } from "@/components/performance-panel";

import { StudioMark } from "@/components/studio-mark";
import { FolderArt } from "./designs/folder-art";
import "./designs/base.css";
import "./designs/studio.css";
import "./workspace.css";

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
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      aria-label={title}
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
  return (
    <AuthGate>
      <StudyWorkspace />
    </AuthGate>
  );
}

function StudyWorkspace() {
  const [mobileNav, setMobileNav] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const toggleLabel = collapsed ? "Expand sidebar" : "Collapse sidebar";
  function toggleSidebar() {
    setCollapsed(!collapsed);
    try {
      localStorage.setItem("ia.sidebarCollapsed", String(!collapsed));
    } catch {
      // Keep the current layout even if browser storage is unavailable.
    }
  }
  const [data, setData] = useState<Workspace | null>(null);
  const [tab, setTab] = useState<"library" | "chat">("library");
  const [scope, setScope] = useState("");
  const [savedOnly, setSavedOnly] = useState(false);
  const [saved, setSaved] = useState<string[]>([]);
  const [grid, setGrid] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [actionId, setActionId] = useState("");
  const actions = data?.documents.find((doc) => doc.id === actionId);
  const searchInput = useRef<HTMLInputElement>(null);
  const menuClose = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    try {
      setCollapsed(localStorage.getItem("ia.sidebarCollapsed") === "true");
      const ids = JSON.parse(localStorage.getItem("ia.bookmarks") || "[]");
      if (Array.isArray(ids))
        setSaved(ids.filter((id) => typeof id === "string"));
    } catch {}
  }, []);
  function bookmark(id: string) {
    const next = saved.includes(id)
      ? saved.filter((key) => key !== id)
      : [...saved, id];
    setSaved(next);
    try {
      localStorage.setItem("ia.bookmarks", JSON.stringify(next));
    } catch {
      setNotice("Bookmarks are only available in this tab.");
    }
  }
  useEffect(() => {
    if (mobileNav) menuClose.current?.focus();
    function keyboard(e: KeyboardEvent) {
      if (document.querySelector("dialog[open]")) return;
      if (e.key === "Escape") {
        setMobileNav(false);
        setShowSources(false);
      }
      if (
        e.key === "/" &&
        !mobileNav &&
        searchInput.current &&
        !(
          e.target instanceof HTMLInputElement ||
          e.target instanceof HTMLTextAreaElement
        )
      ) {
        e.preventDefault();
        searchInput.current.focus();
      }
    }
    const media = window.matchMedia("(max-width:960px)");
    const close = () => setMobileNav(false);
    media.addEventListener("change", close);
    window.addEventListener("keydown", keyboard);
    return () => {
      media.removeEventListener("change", close);
      window.removeEventListener("keydown", keyboard);
    };
  }, [mobileNav]);
  const [search, setSearch] = useState("");
  const [provider, setProvider] = useState("evidence");
  const [keySource, setKeySource] = useState<KeySource>("auto");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [modal, setModal] = useState<"upload" | "subject" | "settings" | "performance" | null>(
    null,
  );

  const [addingSubject, setAddingSubject] = useState(false);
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
  const workspaceRevision = useRef(0);
  const appliedRevision = useRef(0);

  const refresh = useCallback(async () => {
    const revision = ++workspaceRevision.current;
    const workspace = await api<Workspace>("/workspace");
    if (mounted.current && revision > appliedRevision.current) {
      appliedRevision.current = revision;
      setData(workspace);
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    initializeWorkspace()
      .then((workspace) => {
        if (mounted.current) {
          setData(workspace);
          setProvider(workspace.default_provider);
          setKeySource(
            workspace.default_key_source ||
              (workspace.default_provider === "evidence" ||
              workspace.default_provider === "ollama"
                ? "auto"
                : "demo"),
          );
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
  function library(id = "", bookmarks = false) {
    setTab("library");
    setSearch("");
    setSavedOnly(bookmarks);
    setMobileNav(false);
    if (scope !== id) changeScope(id);
    window.scrollTo(0, 0);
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
  function addFiles(incoming: FileList) {
    const selected = Array.from(incoming);
    if (!selected.length || busy) return;
    setError("");
    setFiles((current) => [
      ...current,
      ...selected.filter(
        (file) =>
          !current.some(
            (existing) =>
              existing.name === file.name &&
              existing.size === file.size &&
              existing.lastModified === file.lastModified,
          ),
      ),
    ]);
  }
  function closeForm() {
    if (busy) return;
    setError("");
    setModal(null);
    setFiles([]);
    setDragging(false);
  }
  function openUpload() {
    setError("");
    setAddingSubject(false);
    setNewSubject("");
    setUploadSubject(
      scope ||
        subjects.find((item) => item.name === "General")?.id ||
        subjects[0]?.id ||
        "",
    );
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
      setQuestion("");
      setTab("chat");
      setSources([]);
      setShowSources(false);
      setMobileNav(false);
    });
  }
  function goToPage(page: number) {
    if (
      !viewer ||
      !Number.isInteger(page) ||
      page < 1 ||
      page > viewer.pages.length
    )
      return;
    setViewer({
      ...viewer,
      page,
      excerpt: page === viewer.page ? viewer.excerpt : undefined,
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
          key_source: keySource,
        }),
      );
      setConversationId(result.conversation_id);
      setMessages((current) => [...current, result.message]);
      setSources(result.message.sources);
      if (!result.message.sources.length) setShowSources(false);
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
      await refresh().catch(() => undefined);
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
      (!savedOnly || saved.includes(doc.id)) &&
      (!scope || doc.subject_id === scope) &&
      `${doc.name} ${doc.subject}`
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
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

  const subjects = data?.subjects || [];
  const count = (id: string) => docs.filter((d) => d.subject_id === id).length;
  const folders = subjects.filter(
    (sub) =>
      sub.name !== "General" || count(sub.id) > 0 || subjects.length === 1,
  );
  const home = tab === "library" && !savedOnly && !scope && !search;
  function color(id: string) {
    const sub = subjects.find((s) => s.id === id);
    const known = [
      "Operating Systems",
      "Database Systems",
      "Computer Networks",
    ].indexOf(sub?.name || "");
    return known >= 0
      ? known
      : Math.max(
          0,
          folders.findIndex((s) => s.id === id),
        ) % 3;
  }
  const subjectForm = (modal === "subject" ||
    (modal === "upload" && addingSubject)) && (
    <form
      className="subject-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (busy || !newSubject.trim()) return;
        perform("subject", async () => {
          const subject = await api<{ id: string; name: string }>(
            "/subjects",
            json({ name: newSubject.trim() }),
          );
          // Ignore polls that started before the new subject was committed.
          appliedRevision.current = ++workspaceRevision.current;
          setData(
            (current) =>
              current && {
                ...current,
                subjects: [
                  ...current.subjects.filter((item) => item.id !== subject.id),
                  subject,
                ].sort((a, b) => a.name.localeCompare(b.name)),
              },
          );
          if (modal === "upload") {
            setUploadSubject(subject.id);
            setAddingSubject(false);
            requestAnimationFrame(() =>
              document.getElementById("upload-subject")?.focus(),
            );
          } else {
            library(subject.id);
            setModal(null);
            setNotice("Your new subject is ready.");
          }
          setNewSubject("");
        });
      }}
    >
      <label className="field-label">
        Subject name
        <input
          autoFocus
          required
          maxLength={60}
          disabled={!!busy}
          value={newSubject}
          onChange={(e) => {
            setNewSubject(e.target.value);
            setError("");
          }}
          placeholder="e.g. Machine Learning"
        />
      </label>
      <div className="subject-actions">
        {modal === "upload" && (
          <button
            type="button"
            className="button secondary"
            disabled={!!busy}
            onClick={() => {
              setAddingSubject(false);
              setError("");
              requestAnimationFrame(() =>
                document.getElementById("new-upload-subject")?.focus(),
              );
            }}
          >
            Cancel
          </button>
        )}
        <button
          className="button primary"
          disabled={!!busy || !newSubject.trim()}
        >
          {busy === "subject" ? (
            <LoaderCircle className="spin" size={16} />
          ) : (
            <Plus size={16} />
          )}{" "}
          Create subject
        </button>
      </div>
    </form>
  );
  return (
    <div className="ia-studio workspace">
      <div
        className="st-wrap studio-live"
        data-collapsed={collapsed}
        data-dev={process.env.NODE_ENV === "development" || undefined}
      >
        {mobileNav && (
          <button
            className="st-scrim"
            aria-label="Dismiss navigation"
            onClick={() => setMobileNav(false)}
          />
        )}
        <aside
          id="workspace-sidebar"
          className={mobileNav ? "st-open" : ""}
          onClick={(e) => {
            if ((e.target as Element).closest("button:not(.theme-toggle)"))
              setMobileNav(false);
          }}
        >
          <div className="st-brand">
            <StudioMark />
            <span>IntelliArchive</span>
            <button
              className="ia-icon sidebar-toggle"
              aria-expanded={!collapsed}
              aria-controls="workspace-sidebar"
              aria-label={toggleLabel}
              title={toggleLabel}
              onClick={toggleSidebar}
            >
              {collapsed ? (
                <PanelLeftOpen size={19} />
              ) : (
                <PanelLeftClose size={19} />
              )}
            </button>
            <button
              className="ia-icon st-mobile"
              aria-label="Close navigation"
              ref={menuClose}
            >
              <X />
            </button>
          </div>
          <nav aria-label="Workspace">
            <button
              title="Home"
              aria-label="Home"
              aria-pressed={home}
              disabled={!!busy}
              onClick={() => library()}
            >
              <House />
              <span>Home</span>
            </button>
            <button
              title="Study chat"
              aria-label="Study chat"
              aria-pressed={tab === "chat"}
              onClick={() => {
                setTab("chat");
                window.scrollTo(0, 0);
              }}
            >
              <MessageSquareText />
              <span>Study chat</span>
            </button>
            <button
              aria-label="Bookmarks"
              title="Bookmarks"
              aria-pressed={tab === "library" && savedOnly}
              disabled={!!busy}
              onClick={() => library("", true)}
            >
              <Bookmark />
              <span>Bookmarks</span>
              <span className="saved-count">
                {docs.filter((d) => saved.includes(d.id)).length}
              </span>
            </button>
            <button title="Performance" aria-label="Performance" disabled={!data}
              onClick={() => setModal("performance")}>
              <Activity />
              <span>Performance</span>
            </button>
            <h2>
              <span>Subjects</span>
              <button
                className="add-subject"
                disabled={!data || !!busy}
                aria-label="Create subject"
                title="Create subject"
                onClick={() => {
                  setError("");
                  setNewSubject("");
                  setModal("subject");
                }}
              >
                <Plus className="expanded-action" />
                <FolderPlus className="collapsed-action" />
              </button>
            </h2>
            {subjects.map((sub) => (
              <button
                key={sub.id}
                data-subject={color(sub.id)}
                title={sub.name}
                aria-pressed={scope === sub.id}
                disabled={!!busy}
                onClick={() => library(sub.id)}
              >
                <i />
                <span>{sub.name}</span>
              </button>
            ))}
            <h2>
              <span>Recent chats</span>
              <button
                className="add-subject"
                aria-label="New conversation"
                title="New conversation"
                disabled={!!busy}
                onClick={newChat}
              >
                <Plus className="expanded-action" />
                <SquarePen className="collapsed-action" />
              </button>
            </h2>
            {data?.conversations.slice(0, 5).map((c) => (
              <button
                key={c.id}
                aria-pressed={conversationId === c.id && tab === "chat"}
                disabled={!!busy}
                onClick={() => loadConversation(c)}
              >
                <MessageSquare />
                <span>{c.title}</span>
              </button>
            ))}
            {!data?.conversations.length && <p>No conversations yet</p>}
          </nav>
          <div className="studio-bottom">
            <button
              aria-label="Models & API keys"
              title="Models & API keys"
              onClick={() => setModal("settings")}
            >
              <Settings2 size={18} /> <span>Models & API keys</span>
            </button>
            <ThemeToggle />
          </div>
          <small className="studio-mode">
            {data
              ? data.auth_mode === "supabase"
                ? "Signed-in workspace"
                : "Local workspace"
              : "Connecting…"}
          </small>
        </aside>
        <main inert={mobileNav}>
          <header>
            <button
              className="st-mobile ia-icon"
              aria-label="Open navigation"
              aria-controls="workspace-sidebar"
              aria-expanded={mobileNav}
              onClick={() => setMobileNav(true)}
            >
              <Menu />
            </button>
            {tab === "library" ? (
              <div className="ia-search">
                <Search size={18} />
                <input
                  ref={searchInput}
                  aria-label="Search notes"
                  placeholder="Search notes"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
                {search ? (
                  <button
                    aria-label="Clear search"
                    onClick={() => {
                      setSearch("");
                      searchInput.current?.focus();
                    }}
                  >
                    <X size={16} />
                  </button>
                ) : (
                  <kbd>/</kbd>
                )}
              </div>
            ) : (
              <button className="st-back" onClick={() => library(scope)}>
                <House size={18} /> Study desk
              </button>
            )}
            <button
              className="ia-primary"
              aria-label="Upload notes"
              disabled={!data || !!busy}
              onClick={openUpload}
            >
              <Plus size={18} />
              Upload<span> notes</span>
            </button>
          </header>
          {error && !modal && !actions && !deleting && !viewer && (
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
              <h1>
                {search
                  ? "Search results"
                  : savedOnly
                    ? "Bookmarks"
                    : currentSubject || "Study desk"}
              </h1>
              {home && folders.length > 0 && (
                <>
                  <div className="st-folders">
                    {folders.slice(0, expanded ? undefined : 3).map((sub) => (
                      <button
                        key={sub.id}
                        title={sub.name}
                        data-subject={color(sub.id)}
                        onClick={() => library(sub.id)}
                        disabled={!!busy}
                      >
                        <span className="st-paper" />
                        <span className="st-face">
                          <FolderArt index={color(sub.id)} />
                          <strong>{sub.name}</strong>
                          <span>
                            {count(sub.id)}{" "}
                            {count(sub.id) === 1 ? "note" : "notes"}
                            <ArrowUpRight size={19} />
                          </span>
                        </span>
                      </button>
                    ))}
                  </div>
                  {folders.length > 3 && (
                    <button
                      className="more-folders"
                      onClick={() => setExpanded(!expanded)}
                    >
                      {expanded
                        ? "Show fewer subjects"
                        : "Show all " + folders.length + " subjects"}
                      <ChevronDown size={16} />
                    </button>
                  )}
                </>
              )}
              <section>
                <div className="st-list-title">
                  <h2>
                    {home ? "All notes" : "Notes"}
                    <span>{filtered.length}</span>
                  </h2>
                  {!home && (
                    <button
                      className="st-home"
                      disabled={!!busy}
                      onClick={() => library()}
                    >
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
                {!data ? (
                  <div className="empty-state">
                    <LoaderCircle className="spin" size={25} />
                    <h3>Loading notes…</h3>
                    <p>Start the API if this takes longer than expected.</p>
                  </div>
                ) : filtered.length ? (
                  <div className={grid ? "ia-notes ia-grid" : "ia-notes"}>
                    {filtered.map((doc) => {
                      const marked = saved.includes(doc.id);
                      return (
                        <article
                          key={doc.id}
                          className="ia-note"
                          data-subject={color(doc.subject_id)}
                        >
                          <button
                            className="ia-note-link"
                            aria-label={
                              doc.status === "ready"
                                ? "Read " + doc.name
                                : doc.name + " · " + doc.status
                            }
                            disabled={!!busy}
                            onClick={() =>
                              doc.status === "ready"
                                ? viewDocument(doc.id)
                                : setActionId(doc.id)
                            }
                          >
                            <span className="ia-mini">
                              {doc.status === "processing" ||
                              doc.status === "queued" ? (
                                <LoaderCircle className="spin" size={18} />
                              ) : (
                                <FileText size={19} />
                              )}
                            </span>
                            <span className="ia-name">
                              {doc.name
                                .replace(/\.(pdf|md|txt)$/i, "")
                                .replaceAll("-", " ")}
                              {doc.status !== "ready" && (
                                <small className={doc.status}>
                                  {doc.status === "failed"
                                    ? "Needs attention · Retry"
                                    : doc.status}
                                </small>
                              )}
                            </span>
                            <span className="ia-subject">{doc.subject}</span>
                            <span className="ia-unit">
                              {doc.file_type.toUpperCase()} ·{" "}
                              {formatSize(doc.size)}
                            </span>
                          </button>
                          <div className="note-tools">
                            <button
                              className="ia-icon ia-save"
                              aria-label={
                                (marked
                                  ? "Remove bookmark for "
                                  : "Bookmark ") + doc.name
                              }
                              aria-pressed={marked}
                              onClick={() => bookmark(doc.id)}
                            >
                              <Bookmark
                                size={18}
                                fill={marked ? "currentColor" : "none"}
                              />
                            </button>
                            <button
                              className="ia-icon"
                              aria-label={"Manage " + doc.name}
                              onClick={() => setActionId(doc.id)}
                            >
                              <MoreHorizontal size={19} />
                            </button>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                ) : search || savedOnly ? (
                  <div className="empty-state">
                    <BookOpen />
                    <h3>{search ? "No matching notes" : "No bookmarks yet"}</h3>
                    <p>
                      {search
                        ? "Try another name or subject."
                        : "Select the bookmark icon beside a note to save it here."}
                    </p>
                    <button
                      className="button secondary"
                      onClick={() => library()}
                    >
                      Show all notes
                    </button>
                  </div>
                ) : (
                  <div className="empty-state">
                    <span className="empty-icon">
                      <BookOpen size={28} />
                    </span>
                    <h3>No notes yet</h3>
                    <p>Upload notes or explore the samples.</p>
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
                            library();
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
                  </div>
                )}
              </section>
            </>
          ) : (
            <div className={`chat-layout ${showSources ? "with-sources" : ""}`}>
              <section className="chat-workspace">
                <div className="chat-heading">
                  <div>
                    <h1>Study chat</h1>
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
                      <h2>Ask your notes</h2>
                      <p>
                        {canChat
                          ? "Ask a question or choose a starting point below."
                          : "Upload a note to ask questions and check the original passages."}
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
                            {message.sources.length ? (
                              <>
                                <ShieldCheck size={12} /> Linked to your notes
                              </>
                            ) : (
                              "No sources cited"
                            )}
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
                        <span /> Searching your notes…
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
                          value={`${provider}|${keySource}`}
                          onChange={(event) => {
                            const [id, source] = event.target.value.split("|");
                            setProvider(id);
                            setKeySource(source as KeySource);
                          }}
                          disabled={!!busy}
                        >
                          {data?.providers.flatMap((item) =>
                            providerChoices(item).map((choice) => (
                              <option
                                key={`${item.id}|${choice.source}`}
                                value={`${item.id}|${choice.source}`}
                              >
                                {choice.label}
                              </option>
                            )),
                          )}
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
                      : provider === "ollama"
                        ? "Using the app’s configured local Ollama endpoint."
                        : keySource === "demo"
                          ? `${activeProvider?.name || provider} demo · ${data?.demo_usage?.remaining ?? "—"} questions left today. Add your own key in Models & API keys.`
                          : `Using your ${activeProvider?.name || provider} key. Relevant passages and recent chat context are sent to this provider.`}
                  </p>
                </div>
              </section>
              {showSources && (
                <aside className="sources-panel">
                  <div className="sources-heading">
                    <div>
                      <h3>Sources</h3>
                      <p>Open a passage to read it in context.</p>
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

      {actions && (
        <Modal
          title={actions.name}
          error={error}
          onClose={() => setActionId("")}
        >
          <p className="modal-description">
            {actions.subject} · {actions.file_type.toUpperCase()} ·{" "}
            {formatSize(actions.size)} · {actions.pages} pages ·{" "}
            {new Date(actions.created_at * 1000).toLocaleDateString()}
          </p>
          <p className="help-text">Status · {actions.status}</p>
          {actions.error && <p className="dialog-error">{actions.error}</p>}
          <div className="modal-actions">
            {(actions.status === "failed" || actions.status === "ready") && (
              <button
                className="button secondary"
                disabled={!!busy}
                onClick={() =>
                  perform("retry", async () => {
                    await api("/documents/" + actions.id + "/retry", {
                      method: "POST",
                    });
                    setActionId("");
                    await refresh();
                  })
                }
              >
                <RotateCcw size={16} />
                {actions.status === "failed" ? "Retry" : "Reindex"}
              </button>
            )}
            <button
              className="button danger"
              disabled={!!busy}
              onClick={() => {
                setDeleting(actions);
                setActionId("");
              }}
            >
              <Trash2 size={16} />
              Delete
            </button>
          </div>
        </Modal>
      )}
      {modal === "subject" && (
        <Modal error={error} title="Create subject" onClose={closeForm}>
          {subjectForm}
        </Modal>
      )}
      {modal === "upload" && (
        <Modal error={error} title="Upload notes" onClose={closeForm}>
          {subjectForm}
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (busy || addingSubject || !uploadSubject || !files.length)
                return;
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
                    setFiles((current) =>
                      current.filter((item) => item !== file),
                    );
                  }
                  setModal(null);
                  library(uploadSubject);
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
            {!addingSubject && (
              <div className="upload-destination">
                <label htmlFor="upload-subject">Save to subject</label>
                <button
                  id="new-upload-subject"
                  className="text-button"
                  type="button"
                  disabled={!!busy}
                  onClick={() => {
                    setNewSubject("");
                    setError("");
                    setAddingSubject(true);
                  }}
                >
                  <Plus size={16} />
                  New subject
                </button>
                <select
                  id="upload-subject"
                  disabled={!!busy}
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
              </div>
            )}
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
                addFiles(event.dataTransfer.files);
              }}
            >
              <span className="upload-icon">
                <Upload size={26} />
              </span>
              <strong>Drop your notes here</strong>
              <p>
                or{" "}
                <button
                  type="button"
                  className="text-button"
                  disabled={!!busy}
                  onClick={() => fileInput.current?.click()}
                >
                  browse files
                </button>
              </p>
              <small>
                PDF, TXT or Markdown · up to 10 MB each
                <br />
                Selectable-text PDFs only.
                <br />
                Duplicates in this subject are skipped.
              </small>
              <input
                ref={fileInput}
                type="file"
                accept=".pdf,.txt,.md"
                multiple
                className="visually-hidden"
                aria-label="Select notes to upload"
                disabled={!!busy}
                onChange={(event) => {
                  if (event.target.files) addFiles(event.target.files);
                  event.target.value = "";
                }}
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
                  disabled={!!busy}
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
              disabled={
                addingSubject || !!busy || !files.length || !uploadSubject
              }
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
      {modal === "performance" && (
        <Modal title="Performance" wide onClose={() => setModal(null)}>
          <PerformancePanel />
        </Modal>
      )}
      {modal === "settings" && (
        <Modal
          error={error}
          title="Models & API keys"
          onClose={() => setModal(null)}
          wide
        >
          <ProviderSettings
            providers={data?.providers || []}
            selected={provider}
            source={keySource}
            storageEnabled={!!data?.key_storage_enabled}
            demoRemaining={data?.demo_usage?.remaining}
            onChanged={refresh}
            onSelect={(id, source) => {
              setProvider(id);
              setKeySource(source);
            }}
          />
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
                  if (saved.includes(deleting.id)) bookmark(deleting.id);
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
            <form
              className="page-jump"
              onSubmit={(event) => {
                event.preventDefault();
                const field = event.currentTarget.elements.namedItem(
                  "page",
                ) as HTMLInputElement;
                goToPage(field.valueAsNumber);
              }}
            >
              <label>
                Page{" "}
                <input
                  key={viewer.page}
                  type="number"
                  name="page"
                  aria-label="Page number"
                  min={1}
                  max={viewer.pages.length || 1}
                  required
                  inputMode="numeric"
                  defaultValue={viewer.page}
                  onFocus={(event) => event.currentTarget.select()}
                />
              </label>
              <span aria-live="polite">of {viewer.pages.length || 1}</span>
              <button type="submit">Go</button>
            </form>
            <div>
              <button
                className="icon-button"
                aria-label="Previous page"
                disabled={viewer.page <= 1}
                onClick={() => goToPage(viewer.page - 1)}
              >
                <ArrowLeft size={18} />
              </button>
              <button
                className="icon-button"
                aria-label="Next page"
                disabled={viewer.page >= viewer.pages.length}
                onClick={() => goToPage(viewer.page + 1)}
              >
                <ArrowRight size={18} />
              </button>
              <button
                className="button secondary compact"
                disabled={!!busy}
                onClick={() =>
                  perform("download", () =>
                    downloadOriginal(viewer.documentId, viewer.name),
                  )
                }
              >
                <ArrowDownToLine size={14} /> Original{" "}
                <ExternalLink size={12} />
              </button>
            </div>
          </div>
          <div
            className="viewer-scroll"
            key={viewer.page}
            tabIndex={0}
            role="region"
            aria-label={"Page " + viewer.page + " of " + viewer.pages.length}
          >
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
          </div>
          <p className="help-text">
            Text extracted from your notes. Tables, equations, and layout may
            differ from the original.
          </p>
        </Modal>
      )}
    </div>
  );
}
