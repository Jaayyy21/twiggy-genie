"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "../lib/api";
import { setToken, useToken } from "../lib/token";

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
    <header className="border-b border-leaf-200 bg-white">
      <nav className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-5 gap-y-1 px-4 py-2">
        <Link href="/" className="mr-auto font-display text-2xl font-bold text-leaf-700">
          Twiggy Genie
        </Link>
        {token &&
          PAGES.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              className="py-1 aria-[current=page]:font-semibold aria-[current=page]:underline aria-[current=page]:underline-offset-4"
            >
              {label}
            </Link>
          ))}
        {token && (
          <button onClick={logOut} className="py-1">
            Log out
          </button>
        )}
        {token === null && path !== "/login" && (
          <Link href="/login" className="py-1">
            Log in
          </Link>
        )}
      </nav>
    </header>
  );
}
