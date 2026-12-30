"use client";

import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  Check,
  KeyRound,
  LoaderCircle,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import {
  api,
  json,
  providerChoices,
  type KeySource,
  type Provider,
} from "@/lib/api";

type Props = {
  providers: Provider[];
  selected: string;
  source: KeySource;
  storageEnabled: boolean;
  demoRemaining?: number;
  onSelect: (id: string, source: KeySource) => void;
  onChanged: () => Promise<void>;
};

export function ProviderSettings(props: Props) {
  return (
    <>
      <p className="modal-description">
        Try the Gemini demo, or use your own provider key and model.
      </p>
      <div className="settings-notice">
        <ShieldCheck size={19} />
        <p>
          Personal keys are encrypted for your account. Saved keys are checked
          when used. Removing a saved key does not revoke it with the provider.
        </p>
      </div>
      {!props.storageEnabled && (
        <p className="dialog-error" role="status">
          Personal key storage is not enabled yet. The administrator needs to
          configure its encryption secret and restart the API.
        </p>
      )}
      <div className="provider-grid">
        {props.providers.map((provider) => (
          <ProviderKeyCard key={provider.id} provider={provider} {...props} />
        ))}
      </div>
      <p className="help-text">
        Your key pays for personal-model requests. Search indexing uses your key
        for the app’s embedding provider when saved; otherwise it uses the app’s
        configured embedding service.
      </p>
    </>
  );
}

function ProviderKeyCard({
  provider,
  selected,
  source,
  storageEnabled,
  demoRemaining,
  onSelect,
  onChanged,
}: Props & { provider: Provider }) {
  const [editing, setEditing] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [key, setKey] = useState("");
  const [model, setModel] = useState(provider.model);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const choices = providerChoices(provider);
  const chosen = selected === provider.id;

  async function save(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError("");
    setNotice("");
    try {
      await api(`/provider-keys/${provider.id}`, {
        ...json({ api_key: key.trim(), model: model.trim() }),
        method: "PUT",
      });
      setKey("");
      setEditing(false);
      await onChanged();
      onSelect(provider.id, "personal");
      setNotice("Key saved. It will be checked when used.");
    } catch (error) {
      setError(
        error instanceof Error ? error.message : "The key could not be saved.",
      );
    } finally {
      setPending(false);
    }
  }

  async function remove() {
    setPending(true);
    setError("");
    setNotice("");
    try {
      await api(`/provider-keys/${provider.id}`, { method: "DELETE" });
      await onChanged();
      if (chosen && source === "personal")
        onSelect(
          provider.demo_available ? provider.id : "evidence",
          provider.demo_available ? "demo" : "auto",
        );
      setRemoving(false);
      setNotice("Saved key removed.");
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "The key could not be removed.",
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={`provider-card ${chosen ? "chosen" : ""}`}>
      <div>
        <strong>{provider.name}</strong>
        <span className={provider.available ? "configured" : "unconfigured"}>
          {provider.personal_key
            ? `Key ····${provider.key_last_four}`
            : provider.demo_available
              ? "Demo available"
              : provider.available
                ? "Available"
                : provider.key_supported
                  ? "Add a key"
                  : "Not configured"}
        </span>
      </div>
      <small>{provider.model || "Server endpoint required"}</small>
      {choices.map((choice) => (
        <button
          type="button"
          key={choice.source}
          className="text-button provider-choice"
          disabled={pending}
          onClick={() => onSelect(provider.id, choice.source)}
        >
          {chosen && source === choice.source ? (
            <Check size={13} />
          ) : (
            <ArrowRight size={13} />
          )}
          {choice.source === "personal"
            ? "Use my key"
            : choice.source === "demo"
              ? "Use demo"
              : "Use this model"}
          {chosen && source === choice.source && (
            <span className="visually-hidden"> Selected</span>
          )}
        </button>
      ))}
      {provider.demo_available && demoRemaining !== undefined && (
        <small>{demoRemaining} demo questions left today</small>
      )}
      {provider.key_supported && !editing && !removing && (
        <div className="key-actions">
          <button
            type="button"
            className="text-button"
            disabled={!storageEnabled || pending}
            onClick={() => {
              setEditing(true);
              setKey("");
              setModel(provider.model);
              setError("");
              setNotice("");
            }}
          >
            <KeyRound size={13} />
            {provider.personal_key ? "Replace key" : "Add my key"}
          </button>
          {provider.personal_key && (
            <button
              type="button"
              className="text-button"
              disabled={pending}
              onClick={() => setRemoving(true)}
            >
              <Trash2 size={13} />
              Remove
            </button>
          )}
        </div>
      )}
      {editing && (
        <form className="key-form" onSubmit={save}>
          <label className="field-label">
            API key
            <input
              type="password"
              aria-label={`${provider.name} API key`}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              required
              minLength={8}
              maxLength={4096}
              value={key}
              onChange={(event) => setKey(event.target.value)}
            />
          </label>
          <label className="field-label">
            Model ID
            <input
              required
              maxLength={200}
              value={model}
              onChange={(event) => setModel(event.target.value)}
            />
          </label>
          <div className="key-actions">
            <button
              type="submit"
              className="button primary compact"
              disabled={pending || !key.trim()}
            >
              {pending ? (
                <LoaderCircle className="spin" size={13} />
              ) : (
                <KeyRound size={13} />
              )}
              Save key
            </button>
            <button
              type="button"
              className="text-button"
              disabled={pending}
              onClick={() => {
                setEditing(false);
                setKey("");
                setError("");
              }}
            >
              <X size={13} />
              Cancel
            </button>
          </div>
        </form>
      )}
      {removing && (
        <div className="key-removal">
          <p>Remove this key from your account?</p>
          <div className="key-actions">
            <button
              type="button"
              className="button danger compact"
              disabled={pending}
              onClick={remove}
            >
              Remove saved key
            </button>
            <button
              type="button"
              className="text-button"
              disabled={pending}
              onClick={() => setRemoving(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {error && (
        <p className="dialog-error" role="alert">
          {error}
        </p>
      )}
      {notice && (
        <p className="key-notice" role="status">
          {notice}
        </p>
      )}
    </div>
  );
}
