"use client";
import { useActionState } from "react";
import { signIn } from "@/lib/auth/actions";
import { buttonClass, inputClass } from "@/components/ui";

export function LoginForm() {
  const [state, action, pending] = useActionState(signIn, undefined);
  return (
    <form action={action} className="space-y-3">
      <label className="block text-sm">
        Email
        <input className={inputClass} name="email" type="email" autoComplete="username" required />
      </label>
      <label className="block text-sm">
        Password
        <input className={inputClass} name="password" type="password" autoComplete="current-password" required minLength={8} />
      </label>
      {state?.error ? <p className="text-sm text-red-700 dark:text-red-300" role="alert">{state.error}</p> : null}
      <button className={buttonClass} disabled={pending} type="submit">{pending ? "Signing in…" : "Sign in"}</button>
    </form>
  );
}
