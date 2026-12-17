"use server";
// Server Actions: the browser can trigger them, but they run on the Next.js server.
import { refresh } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { callApi, SESSION_COOKIE } from "@/lib/api";
import { link } from "@/lib/format";

export type FormState = { error?: string };

const NOT_REACHED = "Can't reach the booking system. Check that it is running, then try again.";

export async function logIn(_: FormState, form: FormData): Promise<FormState> {
  const answer = await callApi("/login", {
    method: "POST",
    body: JSON.stringify({ password: String(form.get("password") ?? "") }),
  }).catch(() => null);
  if (!answer) return { error: NOT_REACHED };
  if (answer.status === 429) return { error: "Too many wrong passwords. Try again in 15 minutes." };
  if (answer.status === 401) return { error: "Wrong password." };
  if (!answer.ok) return { error: "Login is not set up. Check STAFF_PASSWORD and API_SECRET in .env." };

  const { session, hours } = await answer.json();
  (await cookies()).set(SESSION_COOKIE, session, {
    httpOnly: true, // JavaScript in the browser can't read it
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    maxAge: hours * 3600,
    path: "/",
  });
  redirect("/");
}

export async function logOut() {
  await callApi("/logout", { method: "POST" }).catch(() => null);
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/login");
}

// FastAPI makes the real decision. Each action only passes on the request and shows the answer.
async function change(path: string, refused: string): Promise<FormState> {
  const answer = await callApi(path, { method: "POST" }).catch(() => null);
  if (!answer) return { error: NOT_REACHED };
  if (answer.status === 401) redirect("/login");
  refresh();
  return answer.ok ? {} : { error: refused };
}

export async function cancelBooking(id: number): Promise<FormState> {
  return change(`/bookings/${Number(id)}/cancel`, "Not cancelled. This booking has just changed.");
}

export async function markAbsent(form: FormData): Promise<FormState> {
  const doctor = String(form.get("doctor") ?? ""), day = String(form.get("day") ?? "");
  const answer = await callApi(`/doctors/${encodeURIComponent(doctor)}/absent?day=${encodeURIComponent(day)}`, { method: "POST" }).catch(() => null);
  if (!answer) return { error: NOT_REACHED };
  if (answer.status === 401) redirect("/login");
  if (!answer.ok) return { error: "Not saved. Reload the page, then try again." };
  const { waiting, call } = await answer.json();
  if (waiting + call > 0) redirect(link("/bookings", { show: "cancelled", month: day.slice(0, 7), doctor })); // who was told, who to call
  refresh();
  return {};
}

export async function markDone(id: number): Promise<FormState> {
  return change(`/help/${Number(id)}/done`, "Already marked as done.");
}
