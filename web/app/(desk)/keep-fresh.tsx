"use client";
// Asks the server for the page again every 15 seconds, so a new emergency or booking shows up without a reload.
import { useRouter } from "next/navigation";
import { useEffect } from "react";

export function KeepFresh() {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => router.refresh(), 15_000);
    return () => clearInterval(timer);
  }, [router]);
  return null;
}
