// Each doctor keeps one colour on every page. The order is the order FastAPI lists them in.
const TONES = [
  { solid: "bg-teal-700", tint: "border-teal-600 bg-teal-100 text-teal-950", hover: "hover:bg-teal-200" },
  { solid: "bg-violet-600", tint: "border-violet-500 bg-violet-100 text-violet-950", hover: "hover:bg-violet-200" },
  { solid: "bg-orange-700", tint: "border-orange-500 bg-orange-100 text-orange-950", hover: "hover:bg-orange-200" },
];

type Named = { id: string; name: string };

export const toneOf = (doctors: Named[], id: string) => TONES[Math.max(0, doctors.findIndex((d) => d.id === id)) % TONES.length];

export function Avatar({ name, solid }: { name: string; solid: string }) {
  const initials = name.replace(/^Dr /, "").split(" ").map((word) => word[0]).join("").slice(0, 2);
  return <span aria-hidden className={`grid size-9 shrink-0 place-items-center rounded-full text-xs font-semibold text-white ${solid}`}>{initials}</span>;
}
