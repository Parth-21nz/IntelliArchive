import { accessToken } from "./auth-client";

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
  demo_model?: string;
  personal_key?: boolean;
  demo_available?: boolean;
  local_available?: boolean;
  key_supported?: boolean;
  key_last_four?: string | null;
};
export type KeySource = "auto" | "personal" | "demo";

export function providerChoices(
  provider: Provider,
): { source: KeySource; label: string }[] {
  const choices: { source: KeySource; label: string }[] = [];
  if (provider.personal_key)
    choices.push({ source: "personal", label: `${provider.name} · My key` });
  const local = ["evidence", "ollama"].includes(provider.id);
  if (
    provider.demo_available ??
    (!local && provider.available && !provider.personal_key)
  )
    choices.push({ source: "demo", label: `${provider.name} · Demo` });
  if (provider.local_available ?? (local && provider.available))
    choices.push({ source: "auto", label: provider.name });
  return choices;
}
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
  default_key_source?: KeySource;
  key_storage_enabled?: boolean;
  demo_usage?: {
    limit: number;
    used: number;
    remaining: number;
    resets_at: number;
  };
  auth_mode?: "local" | "supabase";
  database_backend?: "sqlite" | "postgresql";
  storage_backend?: "local" | "supabase";
};

async function authenticatedFetch(path: string, init?: RequestInit) {
  const headers = new Headers(init?.headers);
  const token = await accessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`/api${path}`, {
    ...init,
    headers,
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
  return response;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(path, init);
  return response.status === 204 ? (undefined as T) : response.json();
}

export async function downloadOriginal(documentId: string, name: string) {
  const response = await authenticatedFetch(`/documents/${documentId}/file`);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

let bootstrap: Promise<Workspace> | null = null;
export function resetWorkspace() {
  bootstrap = null;
}
// React's development remount must not issue two competing anonymous sessions.
export function initializeWorkspace() {
  if (!bootstrap)
    bootstrap = api<Workspace>("/workspace").catch((error) => {
      bootstrap = null;
      throw error;
    });
  return bootstrap;
}
