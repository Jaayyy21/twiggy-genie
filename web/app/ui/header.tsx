"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { api } from "../lib/api";
import { setToken, useDemo, useToken } from "../lib/token";
import { Sprig } from "./icons";

const PAGES = [
  ["/chat", "Order"],
  ["/profile", "Profile"],
  ["/connect", "Connect AI"],
];

// On a small screen the pages are a row of tabs under the name. The demo header holds more, so it
// needs a wider screen before everything fits in one row.
const TAB =
  "order-1 flex h-11 items-center justify-center border-b-4 border-transparent whitespace-nowrap text-leaf-100 hover:text-white aria-[current=page]:border-b-slip aria-[current=page]:font-semibold aria-[current=page]:text-white";
const REAL_TAB = `${TAB} flex-1 px-3 sm:order-none sm:h-15 sm:flex-none sm:border-t-4`;
const DEMO_TAB = `${TAB} flex-auto px-1 max-sm:text-sm lg:order-none lg:h-15 lg:flex-none lg:border-t-4 lg:px-3`;

export function Header() {
  const token = useToken();
  const demo = useDemo();
  const path = usePathname();
  const router = useRouter();

  function leave() {
    // Not awaited: a slow server must not keep the user here. The request already has the token.
    api("/api/auth/logout", { method: "POST" }).catch(() => {});
    setToken(null); // pages that need a login now send the user away
    if (demo) router.push("/");
  }

  return (
    <header className="on-dark bg-leaf-900 text-white">
      <nav className="mx-auto flex max-w-6xl flex-wrap items-center px-4 sm:gap-x-2">
        <Link href={token ? "/chat" : "/"} className={`flex h-15 items-center gap-2 font-display text-2xl ${token && demo ? "max-sm:text-xl max-[359px]:[&>svg]:hidden" : ""}`}>
          <Sprig />
          Twiggy Genie
        </Link>
        {token && demo && (
          <span className="ml-2.5 rounded-(--radius-leaf-sm) bg-slip px-2 py-0.5 text-xs font-semibold text-leaf-900">
            Demo
          </span>
        )}
        <span className="mr-auto" />
        {/* Starts the row of tabs. */}
        {token && <span className={`order-1 w-full ${demo ? "lg:hidden" : "sm:hidden"}`} />}
        {token &&
          PAGES.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              className={demo ? DEMO_TAB : REAL_TAB}
            >
              {label}
            </Link>
          ))}
        {token && demo && (
          <Link
            href="/signup"
            className="order-1 flex h-11 items-center justify-center flex-auto px-1 font-semibold whitespace-nowrap text-slip underline underline-offset-4 hover:text-white max-sm:text-sm lg:order-none lg:ml-4 lg:flex-none"
          >
            Create an account
          </Link>
        )}
        {token && (
          <button onClick={leave} className={`button-account ${demo ? "sm:ml-4" : "sm:ml-8"}`}>
            {demo ? "Exit demo" : "Log out"}
          </button>
        )}
        {token === null && path !== "/login" && (
          <Link href="/login" className="button-account sm:ml-8">
            Log in
          </Link>
        )}
      </nav>
    </header>
  );
}
