"use client";

import { useRouter } from "next/navigation";
import { api } from "../lib/api";
import { setToken } from "../lib/token";
import { Field, Form } from "../ui/form";
import { ProfileFields, readProfile } from "../ui/profile-fields";

export default function SignupPage() {
  const router = useRouter();

  async function signUp(data: FormData) {
    const { token } = await api<{ token: string }>("/api/auth/signup", {
      body: {
        email: data.get("email"),
        password: data.get("password"),
        ...readProfile(data),
      },
    });
    setToken(token);
    router.push("/chat");
  }

  return (
    <main className="mx-auto w-full max-w-md px-4 py-8">
      <h1 className="mb-4 font-display text-3xl font-bold">Create an account</h1>
      <Form button="Create account" onSubmit={signUp}>
        <Field label="Email">
          <input name="email" type="email" className="field" required autoComplete="email" />
        </Field>
        <Field label="Password" hint="At least 8 characters">
          <input
            name="password"
            type="password"
            className="field"
            required
            minLength={8}
            maxLength={128}
            autoComplete="new-password"
          />
        </Field>
        <ProfileFields />
      </Form>
    </main>
  );
}
