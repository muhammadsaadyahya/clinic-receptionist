"use client";
// A Client Component: it opens a window and remembers which doctor was chosen.
import { useActionState, useRef, useState } from "react";
import { count } from "@/lib/format";
import { markAbsent, type FormState } from "../actions";

type Props = { day: string; doctors: { id: string; name: string; left: number }[] };

export function AbsentButton({ day, doctors }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [chosen, setChosen] = useState("");
  const [state, action, pending] = useActionState(async (_: FormState, form: FormData) => {
    const answer = await markAbsent(form);
    if (!answer.error) dialog.current?.close();
    return answer;
  }, {});
  const doctor = doctors.find((d) => d.id === chosen);

  return (
    <>
      <button type="button" onClick={() => dialog.current?.showModal()} aria-haspopup="dialog" className="button">Doctor absent today</button>
      <dialog
        ref={dialog} aria-labelledby="absent-title" onClose={() => setChosen("")} onClick={(e) => e.target === dialog.current && dialog.current.close()}
        className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl bg-white text-body shadow-dialog backdrop:bg-ink/40"
      >
        <form action={action}>
          <input type="hidden" name="day" value={day} />
          <fieldset className="p-6" disabled={pending}>
            <legend className="float-left mb-4 w-full"><h2 id="absent-title" className="text-xl font-semibold tracking-tight">Who is absent today?</h2></legend>
            <div className="clear-both grid gap-2">
              {doctors.map((d) => (
                <label key={d.id} className="flex cursor-pointer items-center gap-3 rounded-lg border border-line px-4 py-3 text-sm hover:bg-soft has-checked:border-action has-checked:bg-wash/40">
                  <input type="radio" name="doctor" value={d.id} required checked={chosen === d.id} onChange={() => setChosen(d.id)} className="size-4 accent-action" />
                  <span className="font-medium text-ink">{d.name}</span>
                  <span className="ml-auto text-muted tabular-nums">{d.left ? `${d.left} left today` : "None left today"}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="border-t border-line bg-soft px-6 py-4">
            <p role="alert" className="mb-3 text-sm font-medium text-danger empty:hidden">{state.error}</p>
            {doctor && (
              <p className="mb-4 text-sm">
                {doctor.left > 0 && `${count(doctor.left)} will be cancelled. Patients get a WhatsApp message, and you'll see who to call. `}
                No one can book {doctor.name} for the rest of today. You can&apos;t undo this.
              </p>
            )}
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" disabled={pending} onClick={() => dialog.current?.close()} className="button">Go back</button>
              <button disabled={pending || !doctor} className="button button-danger">{pending ? "Saving…" : "Yes, mark absent"}</button>
            </div>
          </div>
        </form>
      </dialog>
    </>
  );
}
