"use client";

import { useEffect, useState } from "react";
import { api, errorText } from "../../lib/api";
import type { Dish, Restaurant } from "../../lib/types";

type Loaded = { place: Restaurant & { description: string }; dishes: Dish[] };

export function Menu({ id }: { id: string }) {
  const [loaded, setLoaded] = useState<Loaded>();
  const [note, setNote] = useState("Loading the menu…");

  useEffect(() => {
    const path = `/api/restaurants/${encodeURIComponent(id)}`;
    Promise.all([api<Loaded["place"]>(path), api<{ dishes: Dish[] }>(`${path}/menu`)]).then(
      ([place, menu]) => setLoaded({ place, dishes: menu.dishes }),
      (error) => setNote(errorText(error)),
    );
  }, [id]);

  async function add(dish: Dish) {
    setNote("");
    try {
      await api("/api/cart/items", { body: { dish_id: dish.dish_id } });
      setNote(`${dish.name} is in your cart. Go to Order to finish.`);
    } catch (error) {
      setNote(errorText(error));
    }
  }

  if (!loaded) return <p>{note}</p>;
  const { place, dishes } = loaded;
  return (
    <>
      <h1 className="font-display text-3xl font-bold">{place.name}</h1>
      <p>
        {place.cuisine} in {place.city}, rated {place.rating}. Hours {place.open_hours}.{" "}
        {!place.in_your_city && <strong>It does not deliver to your city. </strong>}
        {!place.is_open && <strong className="text-chilli">Closed now.</strong>}
      </p>
      {/* Written by the restaurant and untrusted. React shows it as plain text, never as HTML. */}
      <blockquote className="mt-2 border-l-4 border-leaf-200 pl-3 text-leaf-700">
        In the restaurant’s own words: “{place.description}”
      </blockquote>
      <p role="status" className="sticky top-0 mt-3 bg-leaf-50 py-2 font-semibold">
        {loaded && note !== "Loading the menu…" && note}
      </p>
      <ul className="divide-y divide-leaf-200">
        {dishes.map((dish) => (
          <li key={dish.dish_id} className="flex items-center justify-between gap-3 py-2">
            <span className={dish.allowed ? "" : "opacity-70"}>
              <strong>{dish.name}</strong> ₹{dish.price}
              <span className="block text-sm">
                {dish.blocked_reason ??
                  `${dish.veg_type}, spice ${dish.spice_level} of 5${
                    dish.allergens.length ? `, contains ${dish.allergens.join(", ")}` : ""
                  }`}
              </span>
            </span>
            {dish.allowed && place.is_open && place.in_your_city && (
              <button className="button-quiet" onClick={() => add(dish)}>
                Add
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
