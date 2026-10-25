import { redirect } from "next/navigation";
import { getVerifiedUserId } from "@/lib/auth/require-owner";
import { LoginForm } from "./login-form";

/**
 * Every route under this layout reads the session cookie, so nothing here can be part of a static shell.
 * Documented opt-out for Cache Components (docs: authentication-with-cache-components → "Migrating an existing app").
 */
export const instant = false;

export default async function LoginPage() {
  if (await getVerifiedUserId()) redirect("/dashboard");
  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center p-6">
      <h1 className="mb-1 text-xl font-semibold">InternPilot AI</h1>
      <p className="mb-6 text-sm text-zinc-600 dark:text-zinc-300">Private, single-owner workspace. Sign in with the owner account created in Supabase. There is no self-service sign-up.</p>
      <LoginForm />
    </main>
  );
}
