"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorText } from "../lib/api";
import { setToken } from "../lib/token";

const DEMO = { diet: "veg", allergens: ["peanuts"], city: "Bengaluru", budget: 500 };

/** Every click creates a fresh user, so two visitors never share a cart. */
export function DemoButton() {
  const router = useRouter();
  const [state, setState] = useState<"idle" | "busy" | string>("idle");

  async function start() {
    setState("busy");
    try {
      const { token } = await api<{ token: string }>("/api/eval/token", { body: DEMO });
      setToken(token);
      router.push("/chat");
    } catch (error) {
      setState(errorText(error));
    }
  }

  return (
    <div>
      <button className="button min-h-12 text-lg" onClick={start} disabled={state === "busy"}>
        {state === "busy" ? "Opening the kitchen…" : "Try the demo"}
      </button>
      {state !== "idle" && state !== "busy" && (
        <p role="alert" className="mt-2 text-chilli">
          {state}
        </p>
      )}
    </div>
  );
}
