"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, errorText } from "../lib/api";
import { setToken } from "../lib/token";

const DEMO = { diet: "veg", allergens: ["peanuts"], city: "Bengaluru", budget: 500 };
const TIMEOUT_MS = 15_000;

/** Every click creates a fresh user, so two visitors never share a cart. */
export function DemoButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const stop = useRef<() => void>(null);

  // Next.js hides a page you leave and keeps its state, so "busy" would still be set on the way
  // back. This cleanup runs when the page is hidden: it cancels the request and resets the button.
  useEffect(
    () => () => {
      stop.current?.();
      setBusy(false);
      setProblem("");
    },
    [],
  );

  async function start() {
    const request = new AbortController();
    const timer = setTimeout(() => {
      request.abort();
      setBusy(false);
      setProblem("The kitchen is taking too long to open. It may be waking up, so please try again.");
    }, TIMEOUT_MS);
    stop.current = () => {
      clearTimeout(timer);
      request.abort();
    };
    setBusy(true);
    setProblem("");
    try {
      const { token } = await api<{ token: string }>("/api/eval/token", {
        body: DEMO,
        signal: request.signal,
      });
      setToken(token, { demo: true });
      router.push("/chat"); // the timer runs on until this page is hidden
    } catch (error) {
      if (request.signal.aborted) return; // too slow, or the visitor left
      clearTimeout(timer);
      setBusy(false);
      setProblem(errorText(error));
    }
  }

  return (
    <div>
      <button className="button min-h-12 text-lg" onClick={start} disabled={busy}>
        {busy ? "Opening the kitchen…" : "Try the demo"}
      </button>
      {problem && (
        <p role="alert" className="mt-2 max-w-xs text-chilli">
          {problem}
        </p>
      )}
    </div>
  );
}

/** Tells a demo visitor whose diet and budget Genie is using. Keep it in step with DEMO. */
export function SampleUserNote() {
  return (
    <p className="mb-3 text-sm text-leaf-700">
      {"You're trying Genie as a sample user: vegetarian, allergic to peanuts, ₹500 budget, Bengaluru."}
    </p>
  );
}
