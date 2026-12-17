// The same bookings as the calendar, as lists: the booked ones by day, and the cancelled ones by who still has to be told.
import { toneOf } from "@/components/doctor";
import { DoctorFilter } from "@/components/doctor-filter";
import { PageHeader, Switch } from "@/components/page-header";
import { getMonth, type Booking, type Month, type Notice } from "@/lib/api";
import { addMonths, clock, count, link, longDay, longMonth } from "@/lib/format";
import { Appointment } from "../appointment";
import { KeepFresh } from "../keep-fresh";

// The most urgent group comes first.
const GROUPS: { title: string; has: Notice[]; look?: string }[] = [
  { title: "Must be called", has: ["call"], look: "text-danger" },
  { title: "WhatsApp message not sent yet", has: ["waiting", "taken"] },
  { title: "Told on WhatsApp", has: ["sent"], look: "text-emerald-700" },
  { title: "Cancelled by the patient", has: [null] },
];

export default async function BookingsPage({ searchParams }: PageProps<"/bookings">) {
  const { month: asked, doctor: wanted, show: tab } = await searchParams;
  const data = await getMonth(typeof asked === "string" && /^20\d\d-(0[1-9]|1[0-2])$/.test(asked) ? asked : undefined);
  const { month, today, doctors } = data;
  const doctor = doctors.find((d) => d.id === wanted)?.id;
  const mine = data.bookings.filter((b) => !doctor || b.doctor_id === doctor);
  const booked = mine.filter((b) => b.status === "booked");
  const cancelled = mine.filter((b) => b.status === "cancelled");
  const show = tab === "cancelled" ? "cancelled" : undefined;

  const byDay = (rows: Booking[]) => [...new Set(rows.map((b) => b.date))].map((day) => (
    <List key={day} title={day === today ? `Today, ${longDay(day)}` : longDay(day)} rows={rows.filter((b) => b.date === day)} doctors={doctors} />
  ));
  const past = booked.filter((b) => b.date < today);
  const coming = booked.filter((b) => b.date >= today);

  return (
    <>
      <PageHeader
        step="month" title="Bookings" note={`${longMonth(month)}: ${count(booked.length).toLowerCase()}, ${cancelled.length || "none"} cancelled`}
        before={link("/bookings", { month: addMonths(month, -1), doctor, show })} today={link("/bookings", { doctor, show })} after={link("/bookings", { month: addMonths(month, 1), doctor, show })}
      >
        <Switch label="Which bookings" choices={[
          { name: "Booked", href: link("/bookings", { month, doctor }), on: !show },
          { name: "Cancelled", href: link("/bookings", { month, doctor, show: "cancelled" }), on: !!show },
        ]} />
      </PageHeader>

      <div className="mt-6">
        <DoctorFilter doctors={doctors} chosen={doctor} linkTo={(id) => link("/bookings", { month, doctor: id, show })} />
      </div>

      {show ? (
        <>
          {cancelled.some((b) => b.notice === "waiting" || b.notice === "taken") && <KeepFresh />}
          {cancelled.length === 0 && <Nothing text="No cancelled bookings" />}
          {GROUPS.map((g) => ({ ...g, rows: cancelled.filter((b) => g.has.includes(b.notice)) })).filter((g) => g.rows.length > 0)
            .map((g) => <List key={g.title} title={`${g.title} (${g.rows.length})`} look={g.look} rows={g.rows} doctors={doctors} withDay />)}
        </>
      ) : (
        <>
          {booked.length === 0 && <Nothing text="No appointments" />}
          {byDay(coming)}
          {past.length > 0 && coming.length > 0 && <h2 className="mt-10 text-lg font-semibold tracking-tight">Earlier this month</h2>}
          {byDay(past)}
        </>
      )}
    </>
  );
}

function Nothing({ text }: { text: string }) {
  return <p className="card mt-4 px-6 py-16 text-center text-sm text-muted">{text} this month</p>;
}

type ListProps = { title: string; look?: string; rows: Booking[]; doctors: Month["doctors"]; withDay?: boolean };

function List({ title, look = "text-ink", rows, doctors, withDay }: ListProps) {
  return (
    <section className="card mt-4 overflow-hidden">
      <h3 className={`border-b border-line bg-soft px-4 py-3 text-sm font-semibold sm:px-5 ${look}`}>{title}</h3>
      <ul className="divide-y divide-line">
        {rows.map((b) => {
          const doctor = doctors.find((d) => d.id === b.doctor_id)?.name ?? "";
          return (
            <li key={b.id} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-0.5 px-4 py-3 text-sm sm:px-5 md:grid-cols-[15rem_minmax(0,1.3fr)_minmax(0,1fr)_9rem_5.5rem]">
              <span className="text-muted tabular-nums max-md:col-start-1">{clock(b.time)}{withDay && `, ${longDay(b.date)}`}</span>
              <span className="min-w-0 truncate font-semibold text-ink max-md:col-start-1 max-md:row-start-1"><bdi>{b.patient_name}</bdi></span>
              <span className="flex items-center gap-2 max-md:col-start-1">
                <span aria-hidden className={`size-2.5 shrink-0 rounded-full ${toneOf(doctors, b.doctor_id).solid}`} />{doctor}
              </span>
              {b.phone
                ? <a href={`tel:${b.phone}`} className={`justify-self-start tabular-nums max-md:col-start-1 hover:underline ${b.notice === "call" ? "font-semibold text-danger" : "text-action-deep"}`}>{b.phone}</a>
                : <span className="text-muted max-md:col-start-1">No phone saved</span>}
              {b.status === "booked" && (
                <div className="justify-self-end max-md:col-start-2 max-md:row-span-4 max-md:row-start-1">
                  <Appointment id={b.id} name={b.patient_name} phone={b.phone} doctor={doctor} when={`${clock(b.time)}, ${longDay(b.date)}`} canCancel={b.can_cancel} className="button">Details</Appointment>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
