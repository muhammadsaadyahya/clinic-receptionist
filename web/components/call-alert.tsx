import Link from "next/link";
import type { Booking } from "@/lib/api";
import { link } from "@/lib/format";
import { Icon } from "./icons";

// Shown on the calendar for every doctor, even when a filter is on, so no patient is forgotten.
export function CallAlert({ bookings, month }: { bookings: Booking[]; month: string }) {
  const n = bookings.filter((b) => b.notice === "call").length;
  if (n === 0) return null;
  return (
    <Link prefetch={false} href={link("/bookings", { show: "cancelled", month })} className="mt-4 flex items-center gap-3 rounded-xl border border-danger/25 bg-danger-wash px-4 py-3 text-sm text-ink hover:border-danger/60">
      <Icon name="alert" className="size-5 text-danger" />
      <span>
        <strong className="font-semibold text-danger">{n === 1 ? "1 patient must be called." : `${n} patients must be called.`}</strong>{" "}
        WhatsApp couldn&apos;t tell them about a cancelled appointment. <span className="font-medium underline underline-offset-4">See who</span>
      </span>
    </Link>
  );
}
