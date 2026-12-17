// The only file that talks to FastAPI. "server-only" makes the build fail if a Client Component ever imports it,
// so the address and the secret can't end up in the browser.
import "server-only";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

export const SESSION_COOKIE = "staff_session";

export type Doctor = { id: string; name: string; speciality: string; start: string; end: string; works: boolean; absent: boolean };
export type Notice = "waiting" | "taken" | "sent" | "call" | null;
export type Booking = {
  id: number; doctor_id: string; date: string; time: string; patient_name: string; phone: string;
  status: "booked" | "cancelled"; can_cancel: boolean; notice: Notice;
};
export type Day = { day: string; today: string; now: string; doctors: Doctor[]; bookings: Booking[] };
export type Month = {
  month: string; today: string; closed: string[]; doctors: { id: string; name: string; off: string[] }[];
  bookings: Booking[];
};
export type Message = { from: "patient" | "bot"; text: string };
export type HelpRequest = {
  id: number; reason: "emergency" | "patient_asked" | "unsure_twice" | "failed_twice"; since: string;
  name: string | null; phone: string; messages: Message[];
};
export type ChatStatus = "booked" | "cancelled" | "past" | "none";
export type ChatRow = { id: number; name: string | null; status: ChatStatus; last: string };
export type ChatList = { counts: { all: number; booked: number; cancelled: number }; more: boolean; chats: ChatRow[] };
export type Chat = ChatRow & {
  phone: string; messages: Message[];
  booking: { id: number; date: string; time: string; doctor_id: string; doctor: string } | null;
};

export async function callApi(path: string, init: RequestInit = {}): Promise<Response> {
  const session = (await cookies()).get(SESSION_COOKIE)?.value ?? "";
  return fetch(`${process.env.FASTAPI_URL ?? "http://127.0.0.1:8000"}/staff${path}`, {
    ...init,
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
    headers: {
      "Content-Type": "application/json",
      "X-API-Secret": process.env.API_SECRET ?? "",
      "X-Staff-Session": session,
    },
  });
}

// FastAPI checks the session on every request, so a page can't show anything without a valid one.
async function load<T>(path: string): Promise<T> {
  const answer = await callApi(path);
  if (answer.status === 401) redirect("/login");
  if (answer.status === 404) notFound();
  if (!answer.ok) throw new Error(`FastAPI answered ${answer.status}`);
  return answer.json();
}

export const getDay = (day?: string) => load<Day>(day ? `/bookings?day=${encodeURIComponent(day)}` : "/bookings");
export const getMonth = (month?: string) => load<Month>(month ? `/month?month=${encodeURIComponent(month)}` : "/month");
export const getHelpRequests = () => load<HelpRequest[]>("/help");
export const getChats = (show: string, page: number) => load<ChatList>(`/chats?show=${encodeURIComponent(show)}&page=${page}`);
export const getChat = (id: number) => load<Chat>(`/chats/${id}`);
