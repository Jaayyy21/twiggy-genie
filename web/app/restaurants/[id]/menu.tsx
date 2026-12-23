"use client";

import { useEffect, useState } from "react";
import { api, errorText } from "../../lib/api";
import { DietMark } from "../../ui/icons";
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
      <h1 className="text-3xl leading-tight font-semibold text-balance">{place.name}</h1>
      <p>
        {place.cuisine} in {place.city}, rated {place.rating}. Hours {place.open_hours}.{" "}
        {!place.in_your_city && <strong>It does not deliver to your city. </strong>}
        {!place.is_open && <strong className="text-chilli">Closed now.</strong>}
      </p>
      {/* Written by the restaurant and untrusted. React shows it as plain text, never as HTML. */}
      <blockquote className="mt-3 border-l-4 border-slip pl-3 text-leaf-700">
        In the restaurant’s own words: “{place.description}”
      </blockquote>
      <p role="status" className="sticky top-0 mt-3 bg-leaf-50 py-2 font-semibold">
        {loaded && note !== "Loading the menu…" && note}
      </p>
      <ul className="card divide-y divide-leaf-100 py-1">
        {dishes.map((dish) => (
          <li key={dish.dish_id} className="flex items-start gap-3 py-3">
            <DietMark type={dish.veg_type} />
            <span className={`flex-1 ${dish.allowed ? "" : "opacity-75"}`}>
              <strong>{dish.name}</strong> <span className="font-semibold tabular-nums">₹{dish.price}</span>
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
