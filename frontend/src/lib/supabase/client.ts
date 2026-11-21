import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

type SupabaseGlobal = typeof globalThis & {
  __insightflowSupabaseClient?: SupabaseClient | null;
};

export const isSupabaseConfigured = Boolean(supabaseUrl && supabaseAnonKey);

/**
 * Keep the client on globalThis. Fast Refresh can re-evaluate this module; a
 * second client would run its own auto-refresh timer against the same rotating
 * refresh token, and Supabase revokes the session when a refresh token is
 * reused. One client per tab keeps token rotation single-owner.
 */
export function getSupabaseClient(): SupabaseClient | null {
  const globalRef = globalThis as SupabaseGlobal;
  if (globalRef.__insightflowSupabaseClient !== undefined) {
    return globalRef.__insightflowSupabaseClient;
  }

  if (!supabaseUrl || !supabaseAnonKey) {
    globalRef.__insightflowSupabaseClient = null;
    return null;
  }

  const client = createClient(supabaseUrl, supabaseAnonKey, {
    auth: {
      autoRefreshToken: true,
      detectSessionInUrl: true,
      persistSession: true,
    },
  });
  globalRef.__insightflowSupabaseClient = client;
  return client;
}
