"use client";
import { createBrowserClient } from "@supabase/ssr";

/** Browser client: publishable key only; all data access is subject to RLS. */
export function createClient() {
  return createBrowserClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!);
}
