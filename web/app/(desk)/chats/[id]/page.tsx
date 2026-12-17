import Link from "next/link";
import { notFound } from "next/navigation";
import { Status } from "@/components/chat-status";
import { Conversation } from "@/components/conversation";
import { Icon } from "@/components/icons";
import { getChat } from "@/lib/api";
import { clock, link, longDay, when } from "@/lib/format";

export default async function ChatPage({ params, searchParams }: PageProps<"/chats/[id]">) {
  const [{ id }, { show }] = await Promise.all([params, searchParams]);
  if (!/^\d{1,9}$/.test(id)) notFound();
  const { name, phone, status, last, booking, messages } = await getChat(Number(id));

  return (
    <div className="max-w-4xl">
      <Link prefetch={false} href={show === "booked" || show === "cancelled" ? `/chats?show=${show}` : "/chats"} className="-ml-1 inline-flex items-center gap-1 text-sm font-medium text-muted hover:text-ink">
        <Icon name="left" /> All chats
      </Link>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        <h1 className="min-w-0 text-3xl leading-tight font-semibold tracking-tight wrap-anywhere sm:text-4xl"><bdi>{name ?? "No name yet"}</bdi></h1>
        <Status status={status} />
      </div>
      <p className="mt-1.5 text-[15px] text-muted tabular-nums">
        {phone && <><a href={`tel:${phone}`} className="font-medium text-action-deep hover:underline">{phone}</a>, </>}last message {when(last)}
      </p>

      <section className="card mt-6">
        {booking && (
          <Link
            prefetch={false} className="flex items-center justify-between gap-4 rounded-t-2xl border-b border-line px-5 py-3.5 text-sm hover:bg-soft"
            href={status === "cancelled" ? link("/bookings", { show: "cancelled", month: booking.date.slice(0, 7) }) : link("/", { day: booking.date, doctor: booking.doctor_id })}
          >
            <span><span className="font-medium text-ink">Appointment #{booking.id}</span> with {booking.doctor}, {longDay(booking.date)}, {clock(booking.time)}</span>
            <span className="shrink-0 font-medium text-action-deep">{status === "cancelled" ? "Cancelled list" : "Open in calendar"}</span>
          </Link>
        )}
        <div className="p-5"><Conversation messages={messages} /></div>
        <p className="rounded-b-2xl border-t border-line bg-soft px-5 py-3 text-sm text-muted">This page is for reading only. To reply, call the patient.</p>
      </section>
    </div>
  );
}
