import { useRef, useState, type FormEvent } from "react";
import { createClient, type Session } from "@supabase/supabase-js";
import { api, json } from "@/lib/api";
import { getAuthClient, getAuthConfiguration } from "@/lib/auth-client";

export function AccountRemoval({ session, onRemoved }: {
  session: Session;
  onRemoved: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function remove(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    if (busy || data.get("confirmation") !== "DELETE" || !session.user.email) return;
    setBusy(true);
    setError("");
    try {
      const config = await getAuthConfiguration();
      // Password confirmation must never replace the workspace's active session.
      const verifier = createClient(config.supabase_url!, config.supabase_publishable_key!, {
        auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false,
                storageKey: "ia-delete-confirmation" },
      });
      const result = await verifier.auth.signInWithPassword({
        email: session.user.email, password: String(data.get("password")),
      });
      if (result.error || result.data.user.id !== session.user.id) {
        setError("Password confirmation failed. Check your password and try again.");
        return;
      }
      try {
        await api("/account", {
          ...json({ password_session: result.data.session.access_token }), method: "DELETE",
        });
      } finally {
        await verifier.auth.signOut({ scope: "local" }).catch(() => {});
      }
      const client = await getAuthClient();
      await client?.auth.signOut({ scope: "local" }).catch(() => {});
      onRemoved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not confirm account deletion.");
    } finally {
      setBusy(false);
    }
  }

  return <>
    <button onClick={() => dialog.current?.showModal()}>Account</button>
    <dialog className="modal account-removal" ref={dialog} aria-labelledby="account-title"
      onCancel={e => { if (busy) e.preventDefault(); }}
      onClose={() => { dialog.current?.querySelector("form")?.reset(); setError(""); }}>
      <form onSubmit={remove}>
        <h2 id="account-title">Delete account</h2>
        <p>This permanently deletes {session.user.email}, all notes, originals, chats and saved API keys in this workspace. This can’t be undone.</p>
        <label className="field-label">Current password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        <label className="field-label">Type DELETE to confirm
          <input name="confirmation" pattern="DELETE" autoComplete="off" required />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="modal-actions">
          <button type="button" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
          <button className="button danger" disabled={busy}>{busy ? "Deleting…" : "Delete account"}</button>
        </div>
      </form>
    </dialog>
  </>;
}
