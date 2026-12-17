import Link from "next/link";
import { toneOf } from "./doctor";

type Props = { doctors: { id: string; name: string }[]; chosen?: string; linkTo: (doctor?: string) => string };

// Plain links, so the choice is in the address: it survives a reload and needs no code in the browser.
export function DoctorFilter({ doctors, chosen, linkTo }: Props) {
  const look = "flex h-9 items-center gap-2 rounded-full border border-line bg-white px-3.5 text-sm text-body hover:bg-soft aria-[current=true]:border-ink aria-[current=true]:bg-ink aria-[current=true]:text-white";
  return (
    <nav aria-label="Show one doctor" className="flex flex-wrap gap-2">
      <Link prefetch={false} href={linkTo()} aria-current={!chosen} className={look}>All doctors</Link>
      {doctors.map((d) => (
        <Link key={d.id} prefetch={false} href={linkTo(d.id)} aria-current={chosen === d.id} className={look}>
          <span aria-hidden className={`size-2.5 rounded-full ring-1 ring-white ${toneOf(doctors, d.id).solid}`} />{d.name}
        </Link>
      ))}
    </nav>
  );
}
