import { createClient, type SupabaseClient } from "@supabase/supabase-js";

export type AuthConfiguration = {
  auth_mode: "local" | "supabase";
  supabase_url: string | null;
  supabase_publishable_key: string | null;
};

let configuration: Promise<AuthConfiguration> | null = null;
let client: SupabaseClient | null = null;

export function getAuthConfiguration() {
  if (!configuration) {
    configuration = fetch("/api/config", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok)
          throw new Error("The API is unavailable. Start it and retry.");
        const config = (await response.json()) as AuthConfiguration;
        if (config.auth_mode !== "local" && config.auth_mode !== "supabase")
          throw new Error("Invalid authentication configuration.");
        return config;
      })
      .catch((error) => {
        configuration = null;
        throw error;
      });
  }
  return configuration;
}

export async function getAuthClient() {
  const configuration = await getAuthConfiguration();
  if (configuration.auth_mode === "local") return null;
  if (!configuration.supabase_url || !configuration.supabase_publishable_key)
    throw new Error("Account sign-in is not configured.");
  // This singleton is browser-only; it is never shared between server requests.
  if (!client)
    client = createClient(
      configuration.supabase_url,
      configuration.supabase_publishable_key,
      {
        auth: {
          flowType: "pkce",
          persistSession: true,
          autoRefreshToken: true,
          detectSessionInUrl: true,
        },
      },
    );
  return client;
}

export async function accessToken() {
  const client = await getAuthClient();
  if (!client) return null;
  const { data, error } = await client.auth.getSession();
  if (error)
    throw new Error("Your session could not be refreshed. Sign in again.");
  return data.session?.access_token || null;
}
