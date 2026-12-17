"use client";
// A Client Component: it opens a window and remembers whether staff clicked Cancel once already. Both need the browser.
import { useActionState, useRef, useState } from "react";
import { Icon } from "@/components/icons";
import { cancelBooking, type FormState } from "../actions";

type Props = {
  id: number; name: string; phone: string; doctor: string; when: string; canCancel: boolean;
  className: string; children: React.ReactNode;
};

export function Appointment({ id, name, phone, doctor, when, canCancel, className, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [sure, setSure] = useState(false);
  const [state, action, pending] = useActionState((): Promise<FormState> => cancelBooking(id), {});
  const close = () => dialog.current?.close();

  return (
    <>
      <button type="button" onClick={() => dialog.current?.showModal()} aria-haspopup="dialog" className={className}>{children}</button>
      <dialog
        ref={dialog} aria-labelledby={`patient-${id}`} onClose={() => setSure(false)} onClick={(e) => e.target === dialog.current && close()}
        className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl bg-white text-body shadow-dialog backdrop:bg-ink/40"
      >
        <div className="p-6">
          <div className="flex items-start justify-between gap-4">
            <h2 id={`patient-${id}`} className="min-w-0 text-xl font-semibold tracking-tight break-words"><bdi>{name}</bdi></h2>
            <button type="button" onClick={close} aria-label="Close" className="-mt-1 -mr-2 grid size-9 shrink-0 place-items-center rounded-lg text-muted hover:bg-soft hover:text-ink">
              <Icon name="close" className="size-5" />
            </button>
          </div>
          <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2.5 text-sm [&_dd]:text-ink [&_dt]:text-muted">
            <dt>Time</dt><dd className="tabular-nums">{when}</dd>
            <dt>Doctor</dt><dd>{doctor}</dd>
            <dt>Phone</dt>
            <dd>{phone ? <a href={`tel:${phone}`} className="font-medium text-action-deep tabular-nums hover:underline">{phone}</a> : "Not saved"}</dd>
            <dt>Booking</dt><dd className="tabular-nums">#{id}</dd>
          </dl>
        </div>
        <div className="border-t border-line bg-soft px-6 py-4">
          <p role="alert" className="mb-3 text-sm font-medium text-danger empty:hidden">{state.error}</p>
          {!canCancel && <p className="text-sm text-muted">This appointment has already started, so it can&apos;t be cancelled.</p>}
          {canCancel && !sure && (
            <div className="flex justify-end">
              <button type="button" onClick={() => setSure(true)} className="button text-danger">Cancel appointment</button>
            </div>
          )}
          {canCancel && sure && (
            <form action={action}>
              <p className="text-sm">The time opens for other patients. If WhatsApp can&apos;t tell this patient, you&apos;ll be asked to call them.</p>
              <div className="mt-4 flex flex-wrap justify-end gap-2">
                <button type="button" disabled={pending} onClick={() => setSure(false)} className="button">Keep it</button>
                <button disabled={pending} autoFocus className="button button-danger">{pending ? "Cancelling…" : "Yes, cancel"}</button>
              </div>
            </form>
          )}
        </div>
      </dialog>
    </>
  );
}
