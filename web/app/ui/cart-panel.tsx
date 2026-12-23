import Link from "next/link";
import { useState } from "react";
import type { Cart } from "../lib/types";
import { ChevronIcon } from "./icons";

/** On a wide screen the cart is always open. On a phone it folds into one line above the chat. */
export function CartPanel({
  cart,
  onQuantity,
}: {
  cart: Cart | null | undefined;
  onQuantity: (dishId: string, quantity: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  const blocked = cart?.items.some((item) => !item.allowed);
  return (
    <section
      className="card px-4 py-2 shadow-sm shadow-leaf-900/10 lg:p-4 lg:shadow-none"
      aria-label="Your cart"
    >
      <div className="flex min-h-7 flex-wrap items-center justify-between gap-x-3">
        <h2 className="text-xl font-semibold">Your cart</h2>
        {cart === undefined && <p>Loading…</p>}
        {cart !== undefined && count === 0 && (
          <p className="text-leaf-700 lg:w-full">
            Empty<span className="hidden lg:inline">. Tell Genie what you feel like.</span>
          </p>
        )}
        {cart && count > 0 && (
          <button
            className="-my-2 flex min-h-11 items-center gap-2 font-semibold lg:hidden"
            aria-expanded={open}
            aria-controls="cart-items"
            onClick={() => setOpen(!open)}
          >
            <span className={`tabular-nums ${cart.over_budget_by > 0 ? "text-chilli" : ""}`}>
              {count} {count === 1 ? "item" : "items"}, ₹{cart.total}
            </span>
            <ChevronIcon open={open} />
          </button>
        )}
      </div>
      {blocked && !open && (
        <p className="text-sm text-chilli lg:hidden">Something here does not fit your profile.</p>
      )}
      {cart?.restaurant && count > 0 && (
        <div
          id="cart-items"
          className={`${open ? "" : "hidden"} max-h-[55dvh] overflow-y-auto pb-2 lg:block lg:max-h-none lg:pb-0`}
        >
          <Link
            href={`/restaurants/${cart.restaurant.restaurant_id}`}
            className="inline-block py-1 text-leaf-700 underline underline-offset-4"
          >
            {cart.restaurant.name}
          </Link>
          <ul className="my-2 divide-y divide-leaf-100 border-y border-leaf-100">
            {cart.items.map((item) => (
              <li key={item.dish_id} className="py-3">
                <div className="flex justify-between gap-2">
                  <span>{item.name}</span>
                  <span className="font-semibold tabular-nums">₹{item.line_total}</span>
                </div>
                <div className="mt-1 flex w-fit items-center rounded-(--radius-leaf-sm) border border-leaf-200">
                  <button
                    className="button-icon text-xl text-leaf-700 hover:bg-leaf-100"
                    aria-label={`One less ${item.name}`}
                    onClick={() => onQuantity(item.dish_id, item.quantity - 1)}
                  >
                    −
                  </button>
                  <span className="w-7 text-center font-semibold tabular-nums">{item.quantity}</span>
                  <button
                    className="button-icon text-xl text-leaf-700 hover:bg-leaf-100"
                    aria-label={`One more ${item.name}`}
                    onClick={() => onQuantity(item.dish_id, item.quantity + 1)}
                  >
                    +
                  </button>
                </div>
                {!item.allowed && <p className="mt-1 text-sm text-chilli">{item.blocked_reason}</p>}
              </li>
            ))}
          </ul>
          <p className="flex justify-between text-lg font-semibold">
            <span>Total</span>
            <span className="tabular-nums">₹{cart.total}</span>
          </p>
          <p className="text-sm">About {cart.eta_minutes} minutes</p>
          {cart.over_budget_by > 0 && (
            <p className="text-sm text-chilli">₹{cart.over_budget_by} above your budget</p>
          )}
        </div>
      )}
      {!!(cart?.extra_allergens.length || cart?.stricter_diet) && (
        <p className="mt-1 text-sm lg:mt-2">
          For this cart:{" "}
          {[...cart.extra_allergens.map((word) => `no ${word}`), cart.stricter_diet]
            .filter(Boolean)
            .join(", ")}
        </p>
      )}
    </section>
  );
}
