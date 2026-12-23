import Link from "next/link";
import type { Cart } from "../lib/types";

export function CartPanel({
  cart,
  onQuantity,
}: {
  cart: Cart | null | undefined;
  onQuantity: (dishId: string, quantity: number) => void;
}) {
  return (
    <section className="card" aria-label="Your cart">
      <h2 className="font-display text-xl font-bold">Your cart</h2>
      {cart === undefined && <p>Loading…</p>}
      {cart !== undefined && !cart?.items.length && (
        <p className="text-leaf-700">Empty. Tell Genie what you feel like.</p>
      )}
      {cart?.restaurant && cart.items.length > 0 && (
        <>
          <Link href={`/restaurants/${cart.restaurant.restaurant_id}`} className="underline">
            {cart.restaurant.name}
          </Link>
          <ul className="my-2 divide-y divide-leaf-100">
            {cart.items.map((item) => (
              <li key={item.dish_id} className="py-2">
                <div className="flex justify-between gap-2">
                  <span>{item.name}</span>
                  <span className="tabular-nums">₹{item.line_total}</span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <button
                    className="button-quiet size-9 p-0"
                    aria-label={`One less ${item.name}`}
                    onClick={() => onQuantity(item.dish_id, item.quantity - 1)}
                  >
                    −
                  </button>
                  <span className="w-6 text-center tabular-nums">{item.quantity}</span>
                  <button
                    className="button-quiet size-9 p-0"
                    aria-label={`One more ${item.name}`}
                    onClick={() => onQuantity(item.dish_id, item.quantity + 1)}
                  >
                    +
                  </button>
                </div>
                {!item.allowed && <p className="text-sm text-chilli">{item.blocked_reason}</p>}
              </li>
            ))}
          </ul>
          <p className="flex justify-between font-semibold">
            <span>Total</span>
            <span className="tabular-nums">₹{cart.total}</span>
          </p>
          <p className="text-sm">About {cart.eta_minutes} minutes</p>
          {cart.over_budget_by > 0 && (
            <p className="text-sm text-chilli">₹{cart.over_budget_by} above your budget</p>
          )}
        </>
      )}
      {!!(cart?.extra_allergens.length || cart?.stricter_diet) && (
        <p className="mt-2 text-sm">
          For this cart:{" "}
          {[...cart.extra_allergens.map((word) => `no ${word}`), cart.stricter_diet]
            .filter(Boolean)
            .join(", ")}
        </p>
      )}
    </section>
  );
}
