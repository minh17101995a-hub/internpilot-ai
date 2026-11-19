import Link from "next/link";
import { redirect } from "next/navigation";
import { getVerifiedUserId, isOwnerConfiguredInDb, requireOwner } from "@/lib/auth/require-owner";
import { signOut } from "@/lib/auth/actions";
import { submissionModeForDisplay } from "@/lib/env";
import { AppError } from "@/lib/errors";
import { Badge, buttonClass } from "@/components/ui";

/**
 * Every route under this layout reads the session cookie, so nothing here can be part of a static shell.
 * Documented opt-out for Cache Components (docs: authentication-with-cache-components → "Migrating an existing app").
 */
export const instant = false;

const NAV = [
  ["/dashboard", "Dashboard"],
  ["/jobs", "Jobs"],
  ["/review", "Review"],
  ["/pipeline", "Pipeline"],
  ["/profile", "Profile"],
  ["/history", "History"],
  ["/activity", "Activity"],
  ["/settings", "Settings"],
] as const;

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const userId = await getVerifiedUserId();
  if (!userId) redirect("/login");
  let ownerInDb = false;
  try {
    const ctx = await requireOwner();
    ownerInDb = await isOwnerConfiguredInDb(ctx);
  } catch (e) {
    if (e instanceof AppError && e.code === "NOT_OWNER") {
      return (
        <main className="mx-auto max-w-md p-8">
          <h1 className="text-lg font-semibold">This account is not the configured owner</h1>
          <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-300">InternPilot is a single-owner system. The signed-in user does not match <code>OWNER_USER_ID</code>. Nothing is shown.</p>
          <form action={signOut} className="mt-4"><button className={buttonClass}>Sign out</button></form>
        </main>
      );
    }
    throw e;
  }
  return (
    <div className="flex min-h-screen">
      <aside className="w-52 shrink-0 border-r border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mb-4 text-sm font-semibold">InternPilot AI</div>
        <nav className="space-y-1 text-sm">
          {NAV.map(([href, label]) => (
            <Link key={href} href={href} className="block rounded px-2 py-1 hover:bg-zinc-100 dark:hover:bg-zinc-800">{label}</Link>
          ))}
        </nav>
        <div className="mt-6 space-y-2 text-xs text-zinc-500">
          <div>Submission mode: <Badge tone={submissionModeForDisplay() === "disabled" ? "ok" : "danger"}>{submissionModeForDisplay()}</Badge></div>
          <div>DB owner: {ownerInDb ? <Badge tone="ok">configured</Badge> : <Badge tone="warn">not set</Badge>}</div>
          <form action={signOut}><button className="underline">Sign out</button></form>
        </div>
      </aside>
      <main className="flex-1 p-6">
        {!ownerInDb ? (
          <div className="mb-4 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-900/30 dark:text-amber-100">
            <strong>Owner not registered in the database.</strong> Run once in the Supabase SQL editor: <code>insert into public.app_owner(owner_id) values (&apos;{userId}&apos;);</code> — until then every write is refused with NOT_OWNER.
          </div>
        ) : null}
        {children}
      </main>
    </div>
  );
}
