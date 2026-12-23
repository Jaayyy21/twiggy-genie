import type { Profile } from "../lib/types";
import { Field } from "./form";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = [
  ["veg", "Vegetarian"],
  ["eggetarian", "Vegetarian plus egg"],
  ["jain", "Jain"],
  ["nonveg", "Everything"],
];

/** The profile part of the sign-up form and of the profile page. */
export function ProfileFields({ profile }: { profile?: Profile }) {
  return (
    <>
      <Field label="Name">
        <input name="name" className="field" required maxLength={80} defaultValue={profile?.name} />
      </Field>
      <Field label="City">
        <select name="city" className="field" defaultValue={profile?.city}>
          {CITIES.map((city) => (
            <option key={city}>{city}</option>
          ))}
        </select>
      </Field>
      <Field label="Address" hint="Delivery times are measured from your city centre.">
        <input
          name="address"
          className="field"
          minLength={5}
          maxLength={300}
          defaultValue={profile?.address}
          autoComplete="street-address"
        />
      </Field>
      <Field label="I eat">
        <select name="diet" className="field" defaultValue={profile?.diet}>
          {DIETS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Allergies" hint="Separate with commas, for example: peanuts, milk, prawns">
        <input name="allergens" className="field" defaultValue={profile?.allergens.join(", ")} />
      </Field>
      <Field label="Usual budget in ₹" hint="Optional. Genie warns you above it.">
        <input
          name="default_budget"
          type="number"
          min={1}
          max={1000000}
          className="field"
          defaultValue={profile?.default_budget ?? ""}
        />
      </Field>
    </>
  );
}

export function readProfile(data: FormData) {
  const text = (name: string) => String(data.get(name) ?? "").trim();
  return {
    name: text("name"),
    city: text("city"),
    address: text("address") || null,
    diet: text("diet"),
    allergens: text("allergens").split(",").map((word) => word.trim()).filter(Boolean),
    default_budget: text("default_budget") ? Number(text("default_budget")) : null,
  };
}
