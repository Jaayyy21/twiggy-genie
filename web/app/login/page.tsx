"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "../lib/api";
import { setToken } from "../lib/token";
import { Field, Form } from "../ui/form";

export default function LoginPage() {
  const router = useRouter();

  async function logIn(data: FormData) {
    const { token } = await api<{ token: string }>("/api/auth/login", {
      body: { email: data.get("email"), password: data.get("password") },
    });
    setToken(token);
    router.push("/chat");
  }

  return (
    <main className="mx-auto w-full max-w-md px-4 py-8">
      <h1 className="mb-4 font-display text-3xl font-bold">Log in</h1>
      <Form button="Log in" onSubmit={logIn}>
        <Field label="Email">
          <input name="email" type="email" className="field" required autoComplete="email" />
        </Field>
        <Field label="Password">
          <input
            name="password"
            type="password"
            className="field"
            required
            autoComplete="current-password"
          />
        </Field>
      </Form>
      <p className="mt-6">
        New here?{" "}
        <Link href="/signup" className="font-semibold underline">
          Create an account
        </Link>
      </p>
    </main>
  );
}
