export function clock(time: string): string {
  const [hour, minute] = time.split(":").map(Number);
  return `${hour % 12 || 12}:${String(minute).padStart(2, "0")} ${hour < 12 ? "AM" : "PM"}`;
}

export const minutes = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3));

// Days are plain dates such as 2026-12-17. UTC on both sides keeps them from moving to the day before or after.
export function longDay(day: string): string {
  return new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(
    new Date(`${day}T00:00:00Z`),
  );
}

export function addDays(day: string, count: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}

// Months are written as 2026-12.
export function longMonth(month: string): string {
  return new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${month}-01T00:00:00Z`));
}

export function addMonths(month: string, count: number): string {
  const date = new Date(`${month}-01T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + count);
  return date.toISOString().slice(0, 7);
}

export const count = (n: number) => `${n || "No"} ${n === 1 ? "appointment" : "appointments"}`;

// A calendar address such as /month?month=2026-12&doctor=sana. Empty parts are left out.
export function link(path: "/" | "/month" | "/bookings", parts: { day?: string; month?: string; doctor?: string; show?: string }): string {
  const query = new URLSearchParams(Object.entries(parts).filter(([, value]) => value)).toString();
  return query ? `${path}?${query}` : path;
}

// A moment from the database, in clinic time.
const moment = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Karachi" });
export const when = (time: string) => moment.format(new Date(time.replace(" ", "T")));
