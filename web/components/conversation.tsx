import type { Message } from "@/lib/api";

const SHOWN = 12;

// The last messages of one chat. Used by both Needs help and Chats.
export function Conversation({ messages }: { messages: Message[] }) {
  if (messages.length === 0) return <p className="text-sm text-muted">No messages saved for this chat.</p>;
  return (
    <>
      {messages.length > SHOWN && <p className="mb-3 text-center text-xs text-muted">Last {SHOWN} messages</p>}
      <ol className="grid gap-3">
        {messages.slice(-SHOWN).map((m, i) => (
          <li key={i} className={`max-w-[85%] sm:max-w-[70%] ${m.from === "patient" ? "justify-self-start" : "justify-self-end"}`}>
            <span className={`mb-1 block text-xs text-muted ${m.from === "bot" ? "text-right" : ""}`}>{m.from === "patient" ? "Patient" : "Bot"}</span>
            <span dir="auto" className={`block rounded-xl px-3.5 py-2.5 text-sm wrap-anywhere whitespace-pre-line text-ink ${m.from === "patient" ? "rounded-tl-sm bg-[#eef1f5]" : "rounded-tr-sm bg-wash"} ${/[\u0600-\u06ff]/.test(m.text) ? "font-urdu leading-[2.2]" : "leading-relaxed"}`}>{m.text}</span>
          </li>
        ))}
      </ol>
    </>
  );
}
