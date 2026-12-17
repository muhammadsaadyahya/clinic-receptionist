"use client";
import { useRouter } from "next/navigation";
import { link } from "@/lib/format";

export function DatePicker({ day, doctor }: { day: string; doctor?: string }) {
  const router = useRouter();
  return (
    <input
      type="date" aria-label="Go to a day" defaultValue={day} className="button"
      onChange={(e) => e.target.value >= "2000-01-01" && router.push(link("/", { day: e.target.value, doctor }))}
    />
  );
}
