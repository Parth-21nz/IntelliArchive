"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import type { Session, SupabaseClient } from "@supabase/supabase-js";
import {
  ArrowRight,
  LoaderCircle,
  LogOut,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { getAuthClient } from "@/lib/auth-client";
import { resetWorkspace } from "@/lib/api";
import { StudioMark } from "./studio-mark";
import { FolderArt } from "@/app/designs/folder-art";
import { ThemeToggle } from "@/components/theme-provider";
import { AccountRemoval } from "./account-removal";

export function AuthGate({ children }: { children: ReactNode }) {
  const [client, setClient] = useState<SupabaseClient | null>(null);
  const [mode, setMode] = useState<"loading" | "local" | "supabase">("loading");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [signup, setSignup] = useState(false);
  const [recovery, setRecovery] = useState<"request" | "change" | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    let unsubscribe: (() => void) | undefined;
    setMode("loading");
    setError("");
    getAuthClient()
      .then(async (client) => {
        if (!active) return;
        if (!client) {
          setMode("local");
          return;
        }
        setClient(client);
        const { data: listener } = client.auth.onAuthStateChange(
          (event, session) => {
            // Do not await SDK methods inside this callback; Supabase holds its session lock.
            if (active) {
              resetWorkspace();
              setSession(session);
              if (event === "PASSWORD_RECOVERY") {
                setRecovery("change");
                setNotice("");
                setError("");
                setConfirmation("");
              }
              if (event === "SIGNED_OUT") setRecovery(null);
              if (event !== "TOKEN_REFRESHED") setPassword("");
            }
          },
        );
        unsubscribe = () => listener.subscription.unsubscribe();
        const { data, error } = await client.auth.getSession();
        if (active) {
          const url = new URL(window.location.href);
          if (url.searchParams.has("error") || url.hash.includes("error=") ||
              (!data.session && url.searchParams.has("code"))) {
            setError("This link is invalid or expired. Request a new link in the same browser.");
            window.history.replaceState(null, "", url.pathname);
          }
          if (error)
            setError(
              "Your sign-in session could not be restored. Please sign in again.",
            );
          setSession(data.session);
          setMode("supabase");
        }
      })
      .catch(() => {
        if (active)
          setError(
            "Could not connect to sign-in. Check the API and cloud configuration.",
          );
      });
    return () => {
      active = false;
      unsubscribe?.();
    };
  }, [retry]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!client || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const credentials = { email: email.trim(), password };
      if (recovery === "request") {
        const { error } = await client.auth.resetPasswordForEmail(credentials.email, {
          redirectTo: window.location.origin,
        });
        if (error) throw error;
        setNotice("If this email has an account, open the reset link in this browser.");
        setRecovery(null);
        return;
      }
      if (recovery === "change") {
        if (!session) throw new Error();
        if (password !== confirmation) {
          setError("The passwords don’t match.");
          return;
        }
        const { error } = await client.auth.updateUser({ password });
        if (error) throw error;
        setPassword("");
        setConfirmation("");
        setRecovery(null);
        setNotice("");
        return;
      }
      if (signup) {
        const { data, error } = await client.auth.signUp({
          ...credentials,
          options: { emailRedirectTo: window.location.origin },
        });
        if (error) throw error;
        if (!data.session) {
          setNotice(
            "Check your email to confirm your account, then return here to sign in. Use the same browser for the confirmation link.",
          );
          setSignup(false);
        }
      } else {
        const { error } = await client.auth.signInWithPassword(credentials);
        if (error) throw error;
      }
      setPassword("");
    } catch {
      setError(
        recovery === "request" ? "Could not request a reset link. Wait a minute and try again."
        : recovery === "change" ? "Password update failed. Try a different password or request a fresh link."
        : signup
          ? "Could not create the account. Check the email, password requirements, and signup settings, then try again."
          : "Could not sign in. Check your email and password, and confirm your email if required.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (mode === "local") return children;
  if (mode === "supabase" && session && recovery !== "change")
    return (
      <div key={session.user.id}>
        <div className="account-strip">
          <span>
            <ShieldCheck size={14} />
            {session.user.email || "Signed-in workspace"}
          </span>
          <AccountRemoval session={session} onRemoved={() => {
            resetWorkspace();
            setError("");
            setSession(null);
            setEmail("");
            setSignup(false);
            setNotice("Your account has been deleted.");
          }} />
          <button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError("");
              try {
                const { error } = await client!.auth.signOut();
                if (error) throw error;
                setNotice("");
                resetWorkspace();
                setSession(null);
              } catch {
                setError("Sign-out could not complete. Try again.");
              } finally {
                setBusy(false);
              }
            }}
          >
            <LogOut size={13} /> Sign out
          </button>
          {error && <span role="alert">{error}</span>}
        </div>
        {children}
      </div>
    );

  return (
    <main className="auth-page">
      <div className="auth-theme-toggle">
        <ThemeToggle />
      </div>
      <div className="sign-in-layout">
        <div className="sign-art" aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <span key={i} data-subject={i}>
              <span className="st-paper" />
              <span className="st-face">
                <FolderArt index={i} />
              </span>
            </span>
          ))}
        </div>
        <section className="auth-card">
          <div className="st-brand">
            <StudioMark />
            IntelliArchive
          </div>
          <h1>
            {mode === "loading"
              ? "Opening your workspace…"
              : recovery === "request" ? "Reset your password"
              : recovery === "change" ? "Choose a new password"
              : signup
                ? "Create your account"
                : "Sign in to your study desk"}
          </h1>
          <p>
            {recovery === "request" ? "Enter your account email to receive a reset link."
             : recovery === "change" ? `Set a new password for ${session?.user.email ?? "your account"}.`
             : "Keep your subjects, sources, and conversations together across your devices."}
          </p>
          {error && (
            <div className="dialog-error" role="alert">
              {error}
            </div>
          )}
          {notice && (
            <div className="auth-notice" role="status">
              <Mail size={18} />
              {notice}
            </div>
          )}
          {mode === "loading" ? (
            <div className="auth-loading">
              {error ? (
                <button
                  className="button secondary"
                  onClick={() => setRetry((value) => value + 1)}
                >
                  Retry connection
                </button>
              ) : (
                <LoaderCircle className="spin" size={24} />
              )}
            </div>
          ) : (
            <>
              <form onSubmit={submit}>
                {recovery !== "change" && <label className="field-label">
                  Email
                  <input
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    required
                    maxLength={254}
                  />
                </label>}
                {recovery !== "request" && <label className="field-label">
                  {recovery === "change" ? "New password" : "Password"}
                  <input
                    type="password"
                    autoComplete={signup || recovery ? "new-password" : "current-password"}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    required
                    minLength={signup || recovery ? 8 : 1}
                    maxLength={128}
                  />
                </label>}
                {recovery === "change" && <label className="field-label">
                  Confirm new password
                  <input type="password" autoComplete="new-password" required
                    value={confirmation} onChange={e => setConfirmation(e.target.value)} />
                </label>}
                <button className="button primary full" disabled={busy}>
                  {busy ? (
                    <LoaderCircle className="spin" size={17} />
                  ) : (
                    <ArrowRight size={17} />
                  )}{" "}
                  {recovery === "request" ? "Send reset link" : recovery === "change" ? "Update password" : signup ? "Create account" : "Sign in"}
                </button>
              </form>
              {!signup && !recovery && <button className="text-button auth-switch" disabled={busy}
                onClick={() => { setRecovery("request"); setError(""); setNotice(""); setPassword(""); }}>
                Forgot password?
              </button>}
              <button
                className="text-button auth-switch"
                disabled={busy}
                onClick={() => {
                  if (recovery === "change") void client?.auth.signOut({scope:"local"});
                  setSignup(recovery ? false : !signup);
                  setRecovery(null);
                  setConfirmation("");
                  setNotice("");
                  setError("");
                  setPassword("");
                }}
              >
                {recovery ? "Back to sign in" : signup
                  ? "Already have an account? Sign in"
                  : "New here? Create an account"}
              </button>
              <p className="help-text">
                <ShieldCheck size={13} /> Sign-in is managed by Supabase. Your
                AI API keys stay on the backend.
              </p>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
