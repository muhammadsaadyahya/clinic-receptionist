const PATHS = {
  calendar: "M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z",
  chat: "M21 12a8 8 0 0 1-8 8H4l2-3.2A8 8 0 1 1 21 12Z",
  list: "M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01",
  left: "m15 18-6-6 6-6",
  right: "m9 18 6-6-6-6",
  logout: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
  close: "M18 6 6 18M6 6l12 12",
  check: "m5 12 5 5L20 7",
  alert: "M12 9v5M12 17v.01M12 3 2 20h20L12 3Z",
  cross: "M12 5v14M5 12h14",
};

export function Icon({ name, className = "size-4" }: { name: keyof typeof PATHS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={name === "cross" ? 3.5 : 1.8}
      strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className}`} aria-hidden>
      <path d={PATHS[name]} />
    </svg>
  );
}

export function Brand() {
  return (
    <div className="flex items-center gap-3">
      <span className="grid size-9 place-items-center rounded-[10px] bg-action text-white"><Icon name="cross" className="size-5" /></span>
      <p className="text-[15px] leading-tight font-semibold text-white">
        Noor Family Clinic
        <span className="block text-xs font-normal text-haze">Front desk</span>
      </p>
    </div>
  );
}
