"use client";

import { type ReactNode, useState } from "react";
import { errorText } from "../lib/api";

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{label}</span>
      {children}
      {hint && <span className="text-sm text-leaf-700">{hint}</span>}
    </label>
  );
}

/** A form that disables its button while saving and shows any error the API returns. */
export function Form({
  button,
  onSubmit,
  children,
}: {
  button: string;
  onSubmit: (data: FormData) => Promise<void>;
  children: ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <form
      className="card space-y-5 p-5"
      onSubmit={async (event) => {
        event.preventDefault(); // keeps what was typed if saving fails
        setBusy(true);
        setError("");
        try {
          await onSubmit(new FormData(event.currentTarget));
        } catch (problem) {
          setError(errorText(problem));
        }
        setBusy(false);
      }}
    >
      {children}
      {error && (
        <p role="alert" className="text-chilli">
          {error}
        </p>
      )}
      <button className="button w-full" disabled={busy}>
        {busy ? "Please wait…" : button}
      </button>
    </form>
  );
}
