"use client";
// Shown when a page can't load its data, for example when FastAPI is off.
export default function ErrorPage() {
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div className="card max-w-md p-8">
        <h1 className="text-xl font-semibold tracking-tight">Can&apos;t load the calendar</h1>
        <p className="mt-2 text-sm">The booking system isn&apos;t answering. Check that it is running, then reload this page.</p>
        <button onClick={() => location.reload()} className="button button-main mt-5">Reload</button>
      </div>
    </main>
  );
}
