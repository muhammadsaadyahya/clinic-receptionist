// To look something up. The list has no message text, because patients may write about their health.
import Link from "next/link";
import { Status } from "@/components/chat-status";
import { Switch } from "@/components/page-header";
import { getChats } from "@/lib/api";
import { when } from "@/lib/format";

const SHOWS = ["all", "booked", "cancelled"] as const;
const address = (show: string, page = 1) => {
  const parts = [show !== "all" && `show=${show}`, page > 1 && `page=${page}`].filter(Boolean).join("&");
  return parts ? `/chats?${parts}` : "/chats";
};

export default async function ChatsPage({ searchParams }: PageProps<"/chats">) {
  const asked = await searchParams;
  const show = SHOWS.find((s) => s === asked.show) ?? "all";
  const page = typeof asked.page === "string" && /^[1-9]\d{0,2}$/.test(asked.page) ? Number(asked.page) : 1;
  const { counts, more, chats } = await getChats(show, page);

  return (
    <div className="max-w-4xl">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
        <div>
          <h1 className="text-3xl leading-tight font-semibold tracking-tight sm:text-4xl">Chats</h1>
          <p className="mt-1.5 text-[15px] text-muted">Open a chat to read it</p>
        </div>
        <Switch label="Which chats" choices={[
          { name: `All (${counts.all})`, href: address("all"), on: show === "all" },
          { name: `Booked (${counts.booked})`, href: address("booked"), on: show === "booked" },
          { name: `Cancelled (${counts.cancelled})`, href: address("cancelled"), on: show === "cancelled" },
        ]} />
      </div>

      {chats.length === 0 ? (
        <p className="card mt-6 px-6 py-16 text-center text-sm text-muted">No chats here</p>
      ) : (
        <ul className="card mt-6 divide-y divide-line overflow-hidden">
          {chats.map((c) => (
            <li key={c.id}>
              <Link prefetch={false} href={`/chats/${c.id}${show === "all" ? "" : `?show=${show}`}`}
                className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 px-5 py-3.5 text-sm hover:bg-soft focus-visible:-outline-offset-2 sm:grid-cols-[minmax(0,1fr)_12rem_6rem]">
                <span className={`truncate ${c.name ? "font-semibold text-ink" : "text-muted"}`}><bdi>{c.name ?? "No name yet"}</bdi></span>
                <span className="text-muted tabular-nums max-sm:col-start-1">{when(c.last)}</span>
                <span className="justify-self-end max-sm:col-start-2 max-sm:row-span-2 max-sm:row-start-1"><Status status={c.status} /></span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {(page > 1 || more) && (
        <nav aria-label="More chats" className="mt-4 flex justify-between">
          {page > 1 ? <Link prefetch={false} href={address(show, page - 1)} className="button">Newer chats</Link> : <span />}
          {more && <Link prefetch={false} href={address(show, page + 1)} className="button">Older chats</Link>}
        </nav>
      )}
    </div>
  );
}
