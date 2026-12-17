import { Brand } from "@/components/icons";
import { LoginForm } from "./login-form";

// A small drawing of a day at the clinic, in the doctors' colours: [doctor, time]
const BLOCKS = [[1, 2], [1, 3], [1, 6], [2, 1], [2, 4], [2, 5], [3, 3], [3, 6], [3, 7]];
const COLOURS = ["bg-teal-500", "bg-violet-400", "bg-orange-400"];

export default function LoginPage() {
  return (
    <main className="grid min-h-dvh grid-rows-[auto_1fr] bg-white lg:grid-cols-[5fr_6fr] lg:grid-rows-1">
      <div className="flex flex-col bg-ink p-5 sm:px-8 lg:p-14">
        <Brand />
        <div className="my-auto hidden lg:block">
          <div aria-hidden className="grid max-w-sm grid-cols-3 grid-rows-[repeat(7,1.25rem)] gap-x-3 gap-y-2">
            {BLOCKS.map(([doctor, time]) => (
              <span key={`${doctor}-${time}`} className={`rounded-md ${COLOURS[doctor - 1]}`} style={{ gridColumn: doctor, gridRow: time }} />
            ))}
          </div>
          <p className="mt-12 max-w-md text-4xl leading-[1.15] font-semibold tracking-tight text-balance text-white">
            Every appointment, and every patient who needs you.
          </p>
        </div>
      </div>
      <div className="grid place-items-center px-5 py-12">
        <div className="w-full max-w-sm">
          <h1 className="text-2xl font-semibold tracking-tight">Log in</h1>
          <p className="mt-1 text-[15px] text-muted">For clinic staff only</p>
          <LoginForm />
        </div>
      </div>
    </main>
  );
}
