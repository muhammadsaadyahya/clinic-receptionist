// A Server Component too: the whole month arrives as finished HTML.
import Link from "next/link";
import { CallAlert } from "@/components/call-alert";
import { toneOf } from "@/components/doctor";
import { DoctorFilter } from "@/components/doctor-filter";
import { PageHeader, Switch } from "@/components/page-header";
import { getMonth, type Booking, type Month } from "@/lib/api";
import { addDays, addMonths, clock, count, link, longDay, longMonth } from "@/lib/format";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const FITS = 3; // bookings in one box. With more, the last line says how many are left.

export default async function MonthPage({ searchParams }: PageProps<"/month">) {
  const { month: asked, doctor: wanted } = await searchParams;
  const data = await getMonth(typeof asked === "string" && /^20\d\d-(0[1-9]|1[0-2])$/.test(asked) ? asked : undefined);
  const { month, today, closed, doctors } = data;
  const only = doctors.find((d) => d.id === wanted);
  const doctor = only?.id;
  const bookings = data.bookings.filter((b) => b.status === "booked" && (!only || b.doctor_id === doctor));
  const first = `${month}-01`;
  const blanks = (new Date(`${first}T00:00:00Z`).getUTCDay() + 6) % 7; // empty boxes before the 1st: weeks start on Monday
  const days = Array.from({ length: 31 }, (_, i) => addDays(first, i))
    .filter((day) => day.startsWith(month))
    .map((day) => ({ day, off: closed.includes(day) ? "Closed" : only?.off.includes(day) ? "Day off" : "", booked: bookings.filter((b) => b.date === day) }));
  const left = (7 - ((blanks + days.length) % 7)) % 7; // and after the last day
  const busy = days.filter((d) => d.booked.length > 0);

  return (
    <>
      <PageHeader
        step="month" title={longMonth(month)} note={count(bookings.length)}
        before={link("/month", { month: addMonths(month, -1), doctor })} today={link("/month", { doctor })} after={link("/month", { month: addMonths(month, 1), doctor })}
      >
        <Switch label="View" choices={[{ name: "Day", href: link("/", { day: today.startsWith(month) ? "" : first, doctor }), on: false }, { name: "Month", href: link("/month", { month, doctor }), on: true }]} />
      </PageHeader>

      <div className="mt-6">
        <DoctorFilter doctors={doctors} chosen={doctor} linkTo={(id) => link("/month", { month, doctor: id })} />
      </div>
      <CallAlert bookings={data.bookings} month={month} />

      <div className="card mt-4 hidden overflow-hidden md:block">
        <div className="grid grid-cols-7 border-b border-line bg-soft text-xs font-medium text-muted" aria-hidden>
          {WEEKDAYS.map((d) => <span key={d} className="px-3 py-2.5">{d}</span>)}
        </div>
        <ol className="-mr-px -mb-px grid grid-cols-7">
          {Array.from({ length: blanks }, (_, i) => <li key={i} aria-hidden className="border-r border-b border-line bg-soft" />)}
          {days.map(({ day, off, booked }) => {
            const shown = booked.length > FITS ? booked.slice(0, FITS - 1) : booked;
            return (
              <li key={day} className={`relative min-h-32 min-w-0 border-r border-b border-line p-2 ${off ? "off-hours" : "hover:bg-soft"}`}>
                <div className="flex items-center justify-between">
                  <Link prefetch={false} href={link("/", { day, doctor })} aria-label={`${longDay(day)}, ${booked.length === 0 && off ? off : count(booked.length)}`}
                    className={`grid size-7 place-items-center rounded-full text-sm tabular-nums after:absolute after:inset-0 ${day === today ? "bg-action font-semibold text-white" : "text-ink"}`}>
                    {Number(day.slice(8))}
                  </Link>
                  {off && <span className="text-xs text-muted">{off}</span>}
                </div>
                <ul className="mt-1.5 grid gap-1">{shown.map((b) => <Chip key={b.id} booking={b} doctors={doctors} />)}</ul>
                {shown.length < booked.length && <p className="mt-1 px-1 text-xs font-medium text-muted">{booked.length - shown.length} more</p>}
              </li>
            );
          })}
          {Array.from({ length: left }, (_, i) => <li key={i} aria-hidden className="border-r border-b border-line bg-soft" />)}
        </ol>
      </div>

      {/* A phone is too narrow for seven columns, so it gets a list of the days that have appointments. */}
      <ol className="card mt-4 divide-y divide-line md:hidden">
        {busy.length === 0 && <li className="px-4 py-10 text-center text-sm text-muted">No appointments this month</li>}
        {busy.map(({ day, booked }) => (
          <li key={day} className="relative p-4">
            <Link prefetch={false} href={link("/", { day, doctor })} className="text-sm font-semibold text-ink after:absolute after:inset-0">{longDay(day)}{day === today && ", today"}</Link>
            <ul className="mt-2 grid gap-1.5">{booked.map((b) => <Chip key={b.id} booking={b} doctors={doctors} />)}</ul>
          </li>
        ))}
      </ol>
    </>
  );
}

function Chip({ booking: b, doctors }: { booking: Booking; doctors: Month["doctors"] }) {
  return (
    <li className={`truncate rounded-[5px] border-l-[3px] px-1.5 py-0.5 text-xs ${toneOf(doctors, b.doctor_id).tint}`}>
      <span className="tabular-nums">{clock(b.time)}</span> <bdi className="font-semibold">{b.patient_name}</bdi>
      <span className="sr-only">, {doctors.find((d) => d.id === b.doctor_id)?.name}</span>
    </li>
  );
}
