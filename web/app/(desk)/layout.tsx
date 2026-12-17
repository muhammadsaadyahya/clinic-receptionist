import { Brand, Icon } from "@/components/icons";
import { getHelpRequests } from "@/lib/api";
import { logOut } from "../actions";
import { KeepFresh } from "./keep-fresh";
import { Tabs } from "./tabs";

// A navy sidebar on wide screens, a navy bar on top on phones.
export default async function DeskLayout({ children }: LayoutProps<"/">) {
  const waiting = (await getHelpRequests()).length;
  return (
    <div className="lg:flex">
      <KeepFresh />
      <header className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-3 bg-ink p-3 sm:px-6 lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-60 lg:shrink-0 lg:flex-col lg:gap-8 lg:px-3 lg:py-6">
        <div className="lg:px-2"><Brand /></div>
        <div className="order-last col-span-2 lg:order-none"><Tabs waiting={waiting} /></div>
        <form action={logOut} className="lg:mt-auto lg:border-t lg:border-white/10 lg:pt-3">
          <button className="flex h-10 w-full items-center gap-3 rounded-lg px-3 text-sm text-haze hover:bg-white/5 hover:text-white">
            <Icon name="logout" className="size-[18px]" /> Log out
          </button>
        </form>
      </header>
      <main className="mx-auto w-full max-w-[1440px] min-w-0 px-4 py-6 sm:px-6 lg:px-10 lg:py-10">{children}</main>
    </div>
  );
}
