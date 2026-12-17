"use client";
import { useActionState } from "react";
import { logIn } from "../actions";

export function LoginForm() {
  const [state, action, pending] = useActionState(logIn, {});
  return (
    <form action={action} className="mt-8 grid">
      <label htmlFor="password" className="text-sm font-medium text-ink">Staff password</label>
      <input
        id="password" name="password" type="password" autoComplete="current-password" required autoFocus aria-describedby="login-error"
        className="mt-1.5 h-11 rounded-lg border border-[#8a95a9] px-3 text-ink outline-none focus:border-action focus:ring-4 focus:ring-wash"
      />
      <p id="login-error" role="alert" className="mt-2 text-sm font-medium text-danger empty:hidden">{state.error}</p>
      <button disabled={pending} className="button button-main mt-5 h-11">{pending ? "Logging in…" : "Log in"}</button>
    </form>
  );
}
