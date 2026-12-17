import { Avatar, toneOf } from "@/components/doctor";
import type { Booking, Day, Doctor } from "@/lib/api";
import { clock, longDay, minutes } from "@/lib/format";
import { Appointment } from "./appointment";

const SLOT = 30; // minutes
const height = (from: number, to: number) => `calc(var(--slot) * ${(to - from) / SLOT})`;

// All doctors share one time scale, so the same height is the same time in every column.
// On a phone there is no room for that, so each doctor becomes a simple list.
export function Schedule({ data, shown, booked }: { data: Day; shown: Doctor[]; booked: Booking[] }) {
  const doctors = shown
    .filter((d) => d.works || booked.some((b) => b.doctor_id === d.id))
    .sort((a, b) => minutes(a.start) - minutes(b.start));
  const first = Math.min(...doctors.map((d) => minutes(d.start)), ...booked.map((b) => minutes(b.time)));
  const last = Math.max(...doctors.map((d) => minutes(d.end)), ...booked.map((b) => minutes(b.time) + SLOT));
  const now = minutes(data.now);
  const showNow = data.day === data.today && now >= first && now <= last;
  const hours = Array.from({ length: Math.ceil((last - first) / 60) }, (_, i) => first + i * 60)
    .filter((m) => !showNow || Math.abs(m - now) > 12); // the time now is written there instead

  return (
    <div className="card overflow-clip [--head:4.5rem] [--slot:2.875rem] md:flex">
      <div className="hidden w-[4.5rem] shrink-0 md:block" aria-hidden>
        <div className="sticky top-0 z-20 h-(--head) border-b border-line bg-white" />
        <div className="relative">
          {hours.map((m) => (
            <span key={m} className={`absolute right-3 text-xs text-muted tabular-nums ${m === first ? "pt-1" : "-translate-y-1/2"}`} style={{ top: height(first, m) }}>
              {clock(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`).replace(":00", "")}
            </span>
          ))}
        </div>
      </div>

      <div className="relative grid min-w-0 grow divide-y divide-line md:auto-cols-fr md:grid-flow-col md:divide-x md:divide-y-0">
        {showNow && (
          <div className="pointer-events-none absolute inset-x-0 z-[5] hidden border-t-2 border-danger md:block" style={{ top: `calc(var(--head) + ${height(first, now)})` }}>
            <span className="absolute top-0 left-0 -translate-x-full -translate-y-[calc(50%+1px)] rounded-full bg-danger px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-white tabular-nums">{clock(data.now)}</span>
          </div>
        )}
        {doctors.map((doctor) => {
          const mine = booked.filter((b) => b.doctor_id === doctor.id);
          const tone = toneOf(data.doctors, doctor.id);
          return (
            <section key={doctor.id} className="min-w-0">
              <div className="flex items-center gap-3 px-4 pt-4 md:sticky md:top-0 md:z-20 md:h-(--head) md:border-b md:border-line md:bg-white md:pt-0">
                <Avatar name={doctor.name} solid={tone.solid} />
                <div className="min-w-0">
                  <h2 className="truncate text-sm font-semibold">{doctor.name}</h2>
                  <p className="truncate text-xs text-muted">
                    {doctor.absent ? <strong className="font-semibold text-danger">Absent, no new bookings</strong>
                      : doctor.works ? `${clock(doctor.start)} to ${clock(doctor.end)}` : "Not working this day"}
                  </p>
                </div>
              </div>
              <div className="relative max-md:p-4 max-md:pt-3 md:off-hours md:h-(--day)" style={{ "--day": height(first, last) } as React.CSSProperties}>
                {doctor.works && !doctor.absent && (
                  <div aria-hidden className="slots absolute inset-x-0 hidden md:block"
                    style={{ top: height(first, minutes(doctor.start)), height: height(minutes(doctor.start), minutes(doctor.end)) }} />
                )}
                {mine.length === 0 && <p className="text-sm text-muted md:sr-only">No appointments</p>}
                <ul className="grid gap-2 md:block">
                  {mine.map((b) => (
                    <li key={b.id} className="min-w-0 md:absolute md:z-10 md:inset-x-1.5 md:top-(--top) md:h-(--slot) md:py-[2px]" style={{ "--top": height(first, minutes(b.time)) } as React.CSSProperties}>
                      <Appointment
                        id={b.id} name={b.patient_name} phone={b.phone} doctor={doctor.name} when={`${clock(b.time)}, ${longDay(data.day)}`} canCancel={b.can_cancel}
                        className={`flex h-full w-full flex-col justify-center rounded-md border-l-[3px] px-2.5 text-left transition-colors max-md:py-2.5 ${tone.tint} ${tone.hover}`}
                      >
                        <span className="block w-full truncate text-[13px] leading-[1.35] font-semibold"><bdi>{b.patient_name}</bdi></span>
                        <span className="block w-full truncate text-xs leading-tight tabular-nums">{clock(b.time)}</span>
                      </Appointment>
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}
