"use client";

import { useRouter } from "next/navigation";
import { type ReactNode, useEffect } from "react";
import { useToken } from "../lib/token";

/** Shows its children only to a logged-in user and sends everyone else to the login page. */
export function SignedIn({ children }: { children: ReactNode }) {
  const token = useToken();
  const router = useRouter();
  useEffect(() => {
    if (token === null) router.replace("/login");
  }, [token, router]);
  if (!token) return <p className="p-6">Loading…</p>;
  return children;
}
