// A Server Component: it loads the data on the server and sends finished HTML. None of this code reaches the browser.
import Link from "next/link";
import { CallAlert } from "@/components/call-alert";
import { DoctorFilter } from "@/components/doctor-filter";
import { PageHeader, Switch } from "@/components/page-header";
import { getDay } from "@/lib/api";
import { addDays, count, link, longDay } from "@/lib/format";
import { AbsentButton } from "./absent-button";
import { DatePicker } from "./date-picker";
import { Schedule } from "./schedule";

const isDay = (text: unknown): text is string => typeof text === "string" && /^\d{4}-\d\d-\d\d$/.test(text) && !Number.isNaN(Date.parse(text));

export default async function DayPage({ searchParams }: PageProps<"/">) {
  const { day: asked, doctor: wanted } = await searchParams;
  const data = await getDay(isDay(asked) ? asked : undefined);
  const { day, today, doctors, bookings } = data;
  const only = doctors.find((d) => d.id === wanted);
  const doctor = only?.id;
  const shown = only ? [only] : doctors;
  const mine = bookings.filter((b) => !only || b.doctor_id === doctor);
  const booked = mine.filter((b) => b.status === "booked");
  const cancelled = mine.length - booked.length;
  // Doctors who can still be marked absent: all who work today, and anyone left half done.
  const left = (id: string) => bookings.filter((b) => b.doctor_id === id && b.can_cancel).length;
  const canBeAbsent = day === today ? doctors.filter((d) => d.works && (!d.absent || left(d.id) > 0)) : [];
  const month = day.slice(0, 7);

  return (
    <>
      <PageHeader
        step="day" title={longDay(day)}
        note={<>
          {day === today ? `Today, ${count(booked.length).toLowerCase()}` : count(booked.length)}
          {cancelled > 0 && <>, <Link prefetch={false} href={link("/bookings", { show: "cancelled", month, doctor })} className="underline underline-offset-4 hover:text-ink">{cancelled} cancelled</Link></>}
        </>}
        before={link("/", { day: addDays(day, -1), doctor })} today={link("/", { doctor })} after={link("/", { day: addDays(day, 1), doctor })}
      >
        <DatePicker key={day} day={day} doctor={doctor} />
        <Switch label="View" choices={[{ name: "Day", href: link("/", { day, doctor }), on: true }, { name: "Month", href: link("/month", { month, doctor }), on: false }]} />
      </PageHeader>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <DoctorFilter doctors={doctors} chosen={doctor} linkTo={(id) => link("/", { day, doctor: id })} />
        {canBeAbsent.length > 0 && <AbsentButton day={day} doctors={canBeAbsent.map((d) => ({ id: d.id, name: d.name, left: left(d.id) }))} />}
      </div>

      <CallAlert bookings={bookings} month={month} />

      <div className="mt-4">
        {shown.some((d) => d.works) || booked.length > 0 ? (
          <Schedule data={data} shown={shown} booked={booked} />
        ) : (
          <div className="card px-6 py-20 text-center">
            <h2 className="text-lg font-semibold">{doctors.some((d) => d.works) ? `${only?.name} doesn't work on this day` : "The clinic is closed"}</h2>
            <p className="mt-1 text-sm text-muted">Choose another day{doctors.some((d) => d.works) && ", or show all doctors"}.</p>
          </div>
        )}
      </div>
    </>
  );
}
