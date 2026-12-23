"use client";

import { useEffect, useState } from "react";
import { api, errorText, events } from "../lib/api";
import type { Order } from "../lib/types";

const STEPS = [
  ["PLACED", "Placed"],
  ["ACCEPTED", "Accepted"],
  ["PREPARING", "Cooking"],
  ["OUT_FOR_DELIVERY", "On the way"],
  ["DELIVERED", "Delivered"],
];

/** Follows one order live: the server pushes every status change. */
export function OrderCard({ initial }: { initial: Order }) {
  const [order, setOrder] = useState(initial);
  const [note, setNote] = useState("");
  const id = initial.order_id;

  useEffect(() => {
    const page = new AbortController();
    (async () => {
      const updates = events<Order>(`/api/orders/${id}/events`, { signal: page.signal });
      for await (const update of updates) setOrder(update);
    })().catch((error) => {
      if (!page.signal.aborted) setNote(errorText(error));
    });
    return () => page.abort();
  }, [id]);

  async function cancel() {
    try {
      setOrder(await api<Order>(`/api/orders/${id}/cancel`, { method: "POST" }));
    } catch (error) {
      setNote(errorText(error));
    }
  }

  const reached = new Set(order.timeline.map((event) => event.status));
  return (
    <section className="card w-full max-w-md animate-arrive motion-reduce:animate-none" aria-label="Order status">
      <h2 className="text-xl leading-snug font-semibold">
        {order.restaurant_name}, ₹{order.total}
      </h2>
      <p className="text-sm">
        {order.items.map((item) => `${item.quantity} × ${item.name}`).join(", ")}
      </p>
      {order.status === "CANCELLED" ? (
        <p className="mt-2 font-semibold text-chilli">Cancelled</p>
      ) : (
        <ol className="mt-4 grid grid-cols-5 text-center text-xs" aria-live="polite">
          {STEPS.map(([status, label]) => (
            <li
              key={status}
              aria-current={order.status === status ? "step" : undefined}
              className="aria-[current=step]:font-semibold"
            >
              {/* The order grows like a twig: a stem, and a leaf for every step reached. */}
              <span
                aria-hidden
                className={`mb-1.5 flex h-7 items-end justify-center border-b-4 transition-colors duration-300 ${
                  reached.has(status) ? "border-leaf-600" : "border-leaf-100"
                }`}
              >
                <span
                  className={`rounded-[0_100%] transition-all duration-300 ${
                    order.status === status
                      ? "size-6 bg-slip"
                      : reached.has(status)
                        ? "size-4 bg-leaf-600"
                        : "size-3 bg-leaf-100"
                  }`}
                />
              </span>
              {label}
            </li>
          ))}
        </ol>
      )}
      {order.can_cancel && (
        <button className="button-quiet mt-3" onClick={cancel}>
          Cancel order
        </button>
      )}
      {note && (
        <p role="alert" className="mt-2 text-sm text-chilli">
          {note}
        </p>
      )}
    </section>
  );
}
