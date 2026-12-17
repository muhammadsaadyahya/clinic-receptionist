"use client";
import { useActionState } from "react";
import { markDone } from "../../actions";

export function DoneButton({ id }: { id: number }) {
  const [state, action, pending] = useActionState(() => markDone(id), {});
  return (
    <form action={action} className="flex items-center gap-3">
      <p role="alert" className="text-sm text-danger empty:hidden">{state.error}</p>
      <button disabled={pending} className="button button-main">
        {pending ? "Saving…" : "Mark as done"}
      </button>
    </form>
  );
}
