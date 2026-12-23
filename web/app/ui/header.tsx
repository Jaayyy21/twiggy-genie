"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "../lib/api";
import { setToken, useToken } from "../lib/token";
import { Sprig } from "./icons";

const PAGES = [
  ["/chat", "Order"],
  ["/profile", "Profile"],
  ["/connect", "Connect AI"],
];

export function Header() {
  const token = useToken();
  const path = usePathname();

  async function logOut() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    setToken(null); // pages that need a login now send the user to the login page
  }

  return (
    <header className="on-dark bg-leaf-900 text-white">
      <nav className="mx-auto flex max-w-6xl flex-wrap items-center px-4 sm:gap-x-2">
        <Link href="/" className="mr-auto flex h-15 items-center gap-2 font-display text-2xl">
          <Sprig />
          Twiggy Genie
        </Link>
        {/* On a phone the pages become a row of tabs under the name. */}
        {token && <span className="order-1 w-full sm:hidden" />}
        {token &&
          PAGES.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              className="order-1 flex h-11 flex-1 items-center justify-center border-b-4 border-transparent px-3 whitespace-nowrap text-leaf-100 hover:text-white aria-[current=page]:border-b-slip aria-[current=page]:font-semibold aria-[current=page]:text-white sm:order-none sm:h-15 sm:flex-none sm:border-t-4"
            >
              {label}
            </Link>
          ))}
        {token && (
          <button onClick={logOut} className="min-h-11 pl-3 text-leaf-100 hover:text-white">
            Log out
          </button>
        )}
        {token === null && path !== "/login" && (
          <Link href="/login" className="flex min-h-11 items-center pl-3 font-semibold">
            Log in
          </Link>
        )}
      </nav>
    </header>
  );
}
