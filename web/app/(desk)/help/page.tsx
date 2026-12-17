import { Icon } from "@/components/icons";
import { getHelpRequests } from "@/lib/api";
import { DoneButton } from "./done-button";

const REASONS = { patient_asked: "Asked for a person", unsure_twice: "The bot didn't understand, twice in a row" };
const SHOWN = 12;
const when = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Karachi" });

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
          <p className="mt-1 max-w-sm text-sm text-muted">Chats the bot can&apos;t handle will appear here.</p>
        </div>
      )}
      <ul className="mt-6 grid max-w-4xl gap-6">
        {requests.map((r) => (
          <li key={r.id} className="card">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
              <div>
                <h2 className="font-semibold tabular-nums">
                  {r.phone ? <a href={`tel:${r.phone}`} className="text-action-deep hover:underline">{r.phone}</a> : "No phone number"}
                </h2>
                <p className="text-sm text-muted">{REASONS[r.reason]}, {when.format(new Date(r.since.replace(" ", "T")))}</p>
              </div>
              <DoneButton id={r.id} />
            </div>
            <div className="p-5">
              {r.messages.length > SHOWN && <p className="mb-3 text-center text-xs text-muted">Last {SHOWN} messages</p>}
              <ol className="grid gap-3">
                {r.messages.slice(-SHOWN).map((m, i) => (
                  <li key={i} className={`max-w-[85%] sm:max-w-[70%] ${m.from === "patient" ? "justify-self-start" : "justify-self-end"}`}>
                    <span className={`mb-1 block text-xs text-muted ${m.from === "bot" ? "text-right" : ""}`}>{m.from === "patient" ? "Patient" : "Bot"}</span>
                    <span dir="auto" className={`block rounded-xl px-3.5 py-2.5 text-sm whitespace-pre-line text-ink ${m.from === "patient" ? "rounded-tl-sm bg-[#eef1f5]" : "rounded-tr-sm bg-wash"} ${/[\u0600-\u06ff]/.test(m.text) ? "font-urdu leading-[2.2]" : "leading-relaxed"}`}>{m.text}</span>
                  </li>
                ))}
              </ol>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
