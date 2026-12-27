"use client";

import Link from "next/link";
import { useDemo, useToken } from "../lib/token";
import { DemoButton } from "./demo-button";

/** The home page's buttons, for a visitor, a demo user or a real account. */
export function HomeButtons() {
  const token = useToken();
  const demo = useDemo();
  const real = Boolean(token) && !demo;
  return (
    // Until the token is known, the buttons take up their space but cannot be seen or used.
    <div className={`space-y-5 ${token === undefined ? "invisible" : ""}`}>
      <div className="flex flex-wrap items-start gap-3">
        {token ? (
          <Link href="/chat" className="button inline-flex min-h-12 items-center text-lg">
            {demo ? "Continue the demo" : "Start ordering"}
          </Link>
        ) : (
          <DemoButton />
        )}
        {!real && (
          <Link href="/signup" className="button-quiet inline-flex min-h-12 items-center px-5 text-lg">
            Create an account
          </Link>
        )}
      </div>
      <p className="text-sm text-leaf-700">
        {!real && "No sign-up needed. "}No real food is delivered.
      </p>
    </div>
  );
}
