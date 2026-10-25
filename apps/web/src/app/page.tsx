import { redirect } from "next/navigation";
/**
 * Every route under this layout reads the session cookie, so nothing here can be part of a static shell.
 * Documented opt-out for Cache Components (docs: authentication-with-cache-components → "Migrating an existing app").
 */
export const instant = false;

export default function Index() {
  redirect("/dashboard");
}
