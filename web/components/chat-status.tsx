import type { ChatStatus } from "@/lib/api";

const STATUS = {
  booked: { text: "Booked", look: "bg-emerald-100 text-emerald-900" },
  cancelled: { text: "Cancelled", look: "bg-red-100 text-red-900" },
  past: { text: "Past visit", look: "bg-[#e9edf3] text-body" },
  none: { text: "No booking", look: "bg-[#e9edf3] text-body" },
};

export function Status({ status }: { status: ChatStatus }) {
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${STATUS[status].look}`}>{STATUS[status].text}</span>;
}
