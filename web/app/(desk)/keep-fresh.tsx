"use client";
// While a message is on its way, ask the server for the page again every 15 seconds, so staff see who was told.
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
