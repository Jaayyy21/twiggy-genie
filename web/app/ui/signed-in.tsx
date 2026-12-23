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
