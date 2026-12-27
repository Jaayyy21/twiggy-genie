"use client";

import { useRouter } from "next/navigation";
import { Fragment, type ReactNode, useEffect } from "react";
import { useDemo, useToken } from "../lib/token";

/** Shows its children only to a logged-in user. Everyone else goes to the login page, or to the
 * home page if they were in the demo. */
export function SignedIn({ children }: { children: ReactNode }) {
  const token = useToken();
  const demo = useDemo();
  const router = useRouter();
  useEffect(() => {
    if (token === null) router.replace(demo ? "/" : "/login");
  }, [token, demo, router]);
  if (!token) return <p className="p-6">Loading…</p>;
  // Next.js keeps hidden pages and their state. The key makes a new user start with a clean page.
  return <Fragment key={token}>{children}</Fragment>;
}

/** Shows its children to visitors and demo users. A real account goes to the chat, also right
 * after logging in or signing up, so those pages only have to save the token. */
export function SignedOut({ children }: { children: ReactNode }) {
  const token = useToken();
  const demo = useDemo();
  const router = useRouter();
  const real = Boolean(token) && !demo;
  useEffect(() => {
    if (real) router.replace("/chat");
  }, [real, router]);
  if (real) return <p className="p-6">Loading…</p>;
  // Until the token is known, the form takes up its space but is not seen.
  return <div className={token === undefined ? "invisible" : undefined}>{children}</div>;
}
