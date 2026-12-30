import chapters from "./chapters.json";

export const designs = [
  {
    id: "folio",
    name: "Folio",
    summary: "Read a note beside the library index.",
  },
  {
    id: "signal",
    name: "Signal",
    summary: "Check an answer against the original passage.",
  },
  {
    id: "studio",
    name: "Studio",
    summary: "Browse subject folders and recent notes.",
  },
] as const;
export type Design = (typeof designs)[number]["id"];
export function isDesign(value: string): value is Design {
  return designs.some((item) => item.id === value);
}

export const subjects = [
  "Operating Systems",
  "Database Systems",
  "Computer Networks",
];
export type Note = {
  title: string;
  subject: string;
  source: string;
  body: string;
};

export const questions = [
  "What are the four conditions for deadlock?",
  "How do TCP and UDP differ?",
  "What does ACID mean?",
];

export const conditions = [
  ["Mutual exclusion", "Only one process can use a resource at a time."],
  ["Hold and wait", "A process holds a resource while waiting for another."],
  [
    "No preemption",
    "A resource can only be released by the process holding it.",
  ],
  [
    "Circular wait",
    "Each process in a cycle waits for a resource held by the next.",
  ],
];

// Each heading from the three Markdown files in examples/ becomes a readable note.
export const notes: Note[] = chapters;
export const initialNote = notes[0];
export type Turn = {
  question: string;
  note?: Note;
  explain?: boolean;
  passage?: string;
  scope?: string;
  topic?: Note;
};
export const firstTurn: Turn = {
  question: questions[0],
  note: initialNote,
  explain: true,
};

// Previews stay offline. Return a matching passage without calling a model or storing files.
export function findPassage(
  question: string,
  library: Note[],
  context?: Note,
): Turn {
  const words =
    question
      .toLowerCase()
      .match(/[\p{L}\p{N}]+/gu)
      ?.filter(
        (word) =>
          word.length > 1 &&
          !/^(an|if|what|why|where|when|which|who|how|and|the|for|are|can|does|has|is|of|do|in|to|my|it|you|this|on|me|more|about|explain|mean|give|with|from)$/.test(
            word,
          ),
      ) ?? [];
  const ranked = library
    .map((note) => {
      const title = note.title.toLowerCase();
      const body = note.body.toLowerCase();
      const score = words.reduce(
        (total, word) =>
          total + (title.includes(word) ? 4 : body.includes(word) ? 1 : 0),
        0,
      );
      return { note, score };
    })
    .sort((a, b) => b.score - a.score);
  const note =
    context && question === "Explain " + context.title
      ? context
      : ranked[0]?.score
        ? ranked[0].note
        : context && /\b(this|it|more|that)\b/i.test(question)
          ? context
          : undefined;
  // Show a short window around the match. The citation still opens the complete note.
  let passage: string | undefined;
  if (note && note.body.length > 900) {
    const body = note.body.toLowerCase();
    const offsets = words
      .map((word) => body.indexOf(word))
      .filter((index) => index >= 0);
    const start = Math.max(
      0,
      (offsets.length ? Math.min(...offsets) : 0) - 200,
    );
    const end = start + 800;
    passage =
      (start ? "…" : "") +
      note.body.slice(start, end) +
      (end < note.body.length ? "…" : "");
  }
  return {
    question,
    passage,
    note,
    explain:
      note === initialNote && /condition|necessary|requirement/i.test(question),
  };
}
