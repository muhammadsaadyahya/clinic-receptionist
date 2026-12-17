import Link from "next/link";
import { Icon } from "./icons";

type Props = {
  title: string; note: React.ReactNode; step: "day" | "month";
  before: string; today: string; after: string; children?: React.ReactNode;
};

// The title, and the buttons to go back and forward one day or month.
export function PageHeader({ title, note, step, before, today, after, children }: Props) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
      <div>
        <h1 className="text-3xl leading-tight font-semibold tracking-tight text-balance sm:text-4xl">{title}</h1>
        <p className="mt-1.5 text-[15px] text-muted">{note}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <nav aria-label={`Change the ${step}`} className="flex gap-1">
          <Link prefetch={false} href={before} aria-label={`Previous ${step}`} className="button w-10 px-0"><Icon name="left" /></Link>
          <Link prefetch={false} href={today} className="button">{step === "day" ? "Today" : "This month"}</Link>
          <Link prefetch={false} href={after} aria-label={`Next ${step}`} className="button w-10 px-0"><Icon name="right" /></Link>
        </nav>
        {children}
      </div>
    </div>
  );
}

// Two or more choices side by side, with one switched on.
export function Switch({ label, choices }: { label: string; choices: { name: string; href: string; on: boolean }[] }) {
  return (
    <nav aria-label={label} className="flex rounded-lg border border-line bg-white p-[3px]">
      {choices.map((c) => (
        <Link key={c.name} prefetch={false} href={c.href} aria-current={c.on ? "page" : undefined}
          className="grid h-8 place-items-center rounded-md px-3.5 text-sm font-medium text-muted hover:text-ink aria-[current=page]:bg-action aria-[current=page]:text-white">
          {c.name}
        </Link>
      ))}
    </nav>
  );
}
