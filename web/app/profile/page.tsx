"use client";

import { useEffect, useState } from "react";
import { api, errorText } from "../lib/api";
import type { Profile } from "../lib/types";
import { Form } from "../ui/form";
import { ProfileFields, readProfile } from "../ui/profile-fields";
import { SignedIn } from "../ui/signed-in";

function ProfileForm() {
  const [profile, setProfile] = useState<Profile>();
  const [note, setNote] = useState("");

  useEffect(() => {
    api<Profile>("/api/profile").then(setProfile, (error) => setNote(errorText(error)));
  }, []);

  async function save(data: FormData) {
    setNote("");
    setProfile(await api<Profile>("/api/profile", { method: "PATCH", body: readProfile(data) }));
    setNote("Saved. Your cart is checked against this from now on.");
  }

  if (!profile) return <p>{note || "Loading your profile…"}</p>;
  return (
    <>
      {profile.unverified_allergens.length > 0 && (
        <p role="alert" className="mb-4 rounded-lg border border-chilli p-3 text-chilli">
          Twiggy has no data on {profile.unverified_allergens.join(", ")}, so it cannot keep you
          safe from it. Ordering is off until you change this allergy.
        </p>
      )}
      {/* The key resets the inputs to what was saved: "prawns" comes back as "shellfish". */}
      <Form button="Save" onSubmit={save} key={JSON.stringify(profile)}>
        <ProfileFields profile={profile} />
      </Form>
      <p role="status" className="mt-3">
        {note}
      </p>
    </>
  );
}

export default function ProfilePage() {
  return (
    <main className="mx-auto w-full max-w-md px-4 py-8">
      <h1 className="mb-4 font-display text-3xl font-bold">Your profile</h1>
      <SignedIn>
        <ProfileForm />
      </SignedIn>
    </main>
  );
}
