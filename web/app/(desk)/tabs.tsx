"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon } from "@/components/icons";

export function Tabs({ waiting }: { waiting: number }) {
  const path = usePathname();
  const on = (...paths: string[]) => (paths.includes(path.startsWith("/chats/") ? "/chats" : path) ? "page" : undefined);
  const item = "flex items-center gap-2 whitespace-nowrap rounded-lg px-2.5 py-2 text-sm text-haze sm:gap-3 sm:px-3 hover:bg-white/5 hover:text-white aria-[current=page]:bg-white/10 aria-[current=page]:font-medium aria-[current=page]:text-white";
  return (
    <nav className="flex gap-1 lg:flex-col" aria-label="Pages">
      <Link href="/" prefetch={false} aria-current={on("/", "/month")} className={item}>
        <Icon name="calendar" className="size-[18px] max-sm:hidden" /> Calendar
      </Link>
      <Link href="/bookings" prefetch={false} aria-current={on("/bookings")} className={item}>
        <Icon name="list" className="size-[18px] max-sm:hidden" /> Bookings
      </Link>
      <Link href="/chats" prefetch={false} aria-current={on("/chats")} className={item}>
        <Icon name="chat" className="size-[18px] max-sm:hidden" /> Chats
      </Link>
      <Link href="/help" prefetch={false} aria-current={on("/help")} className={item}>
        <Icon name="alert" className="size-[18px] max-sm:hidden" /> Needs help
        {waiting > 0 && <span className="ml-auto rounded-full bg-white px-2 text-xs leading-5 font-semibold text-ink tabular-nums">{waiting}</span>}
      </Link>
    </nav>
  );
}
