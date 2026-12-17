// A to-do list: only chats that wait for a person. FastAPI puts emergencies first.
import { Conversation } from "@/components/conversation";
import { Icon } from "@/components/icons";
import { getHelpRequests } from "@/lib/api";
import { when } from "@/lib/format";
import { DoneButton } from "./done-button";

const REASONS = {
  emergency: "May be an emergency. The bot told them to call 1122.",
  patient_asked: "Asked for a person",
  unsure_twice: "The bot didn't understand, twice in a row",
  failed_twice: "The bot couldn't help, twice in a row",
};

export default async function HelpPage() {
  const requests = await getHelpRequests();
  return (
    <>
      <h1 className="text-3xl leading-tight font-semibold tracking-tight sm:text-4xl">Needs help</h1>
      <p className="mt-1.5 text-[15px] text-muted">Patients who need a person to reply or call</p>
      {requests.length === 0 && (
        <div className="card mt-6 grid justify-items-center px-6 py-20 text-center">
          <span className="grid size-12 place-items-center rounded-xl border border-line text-emerald-700"><Icon name="check" className="size-5" /></span>
          <h2 className="mt-4 font-semibold">No one is waiting</h2>
          <p className="mt-1 max-w-sm text-sm text-muted">Emergencies and chats the bot can&apos;t handle will appear here.</p>
        </div>
      )}
      <ul className="mt-6 grid max-w-4xl gap-4">
        {requests.map((r) => {
          const urgent = r.reason === "emergency";
          return (
            <li key={r.id} className={`card overflow-clip ${urgent ? "border-danger/40" : ""}`}>
              {urgent && (
                <p className="flex items-center gap-2 bg-danger px-5 py-2 text-sm font-semibold text-white"><Icon name="alert" /> Emergency</p>
              )}
              <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                <div className="min-w-0 text-sm">
                  <h2 className="text-base font-semibold"><bdi>{r.name ?? "No name yet"}</bdi></h2>
                  <p>{REASONS[r.reason]}</p>
                  <p className="mt-1 text-muted tabular-nums">
                    {r.phone ? <a href={`tel:${r.phone}`} className="font-medium text-action-deep hover:underline">{r.phone}</a> : "No phone number"}, {when(r.since)}
                  </p>
                </div>
                <DoneButton id={r.id} />
              </div>
              <details className="border-t border-line">
                <summary className="cursor-pointer px-5 py-3 text-sm font-medium text-ink hover:bg-soft">Read the conversation</summary>
                <div className="border-t border-line p-5"><Conversation messages={r.messages} /></div>
              </details>
            </li>
          );
        })}
      </ul>
    </>
  );
}
