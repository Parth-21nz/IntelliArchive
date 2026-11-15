export type Subject = { id: string; name: string };
export type Document = {
  id: string;
  subject_id: string;
  subject: string;
  name: string;
  file_type: string;
  size: number;
  status: "queued" | "processing" | "ready" | "failed";
  error: string | null;
  pages: number;
  chunk_count: number;
  created_at: number;
  embedding_model: string;
};
export type Provider = {
  id: string;
  name: string;
  model: string;
  available: boolean;
};
export type Conversation = {
  id: string;
  subject_id: string | null;
  title: string;
  created_at: number;
};
export type Source = {
  id: string;
  chunk_id: string;
  document_id: string;
  name: string;
  page: number;
  text: string;
};
export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  provider?: string;
  model?: string;
  latency_ms?: number;
};
export type Workspace = {
  subjects: Subject[];
  documents: Document[];
  conversations: Conversation[];
  providers: Provider[];
  default_provider: string;
  embedding_model: string;
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    credentials: "same-origin",
    cache: "no-store",
  });
  if (!response.ok) {
    let detail = "Something went wrong. Please try again.";
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      detail =
        response.status === 502
          ? "The API is unavailable. Start the backend and try again."
          : response.status >= 500
            ? `The request could not be completed (HTTP ${response.status}). Please try again.`
            : detail;
    }
    throw new Error(detail);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

let bootstrap: Promise<Workspace> | null = null;
// React's development remount must not issue two competing anonymous sessions.
export function initializeWorkspace() {
  if (!bootstrap)
    bootstrap = api<Workspace>("/workspace").catch((error) => {
      bootstrap = null;
      throw error;
    });
  return bootstrap;
}
