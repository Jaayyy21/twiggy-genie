import type { Preview } from "../lib/types";

export function PreviewCard({
  preview,
  active,
  onConfirm,
  onEdit,
}: {
  preview: Preview;
  active: boolean;
  onConfirm: () => void;
  onEdit: () => void;
}) {
  return (
    <section className="slip w-full animate-arrive motion-reduce:animate-none max-w-sm" aria-label="Order preview">
      <h2 className="text-2xl leading-tight font-semibold">Order preview</h2>
      <p className="text-sm">
        {preview.restaurant?.name}, about {preview.eta_minutes} minutes
      </p>
      <ul className="my-2 border-y border-dashed border-leaf-900 py-2">
        {preview.items.map((item) => (
          <li key={item.dish_id} className="flex justify-between gap-3">
            <span>
              {item.quantity} × {item.name}
            </span>
            <span className="font-semibold tabular-nums">₹{item.line_total}</span>
          </li>
        ))}
      </ul>
      <p className="flex justify-between text-xl font-semibold">
        <span>Total</span>
        <span className="tabular-nums">₹{preview.total}</span>
      </p>
      {preview.over_budget_by > 0 && (
        <p className="font-semibold text-chilli">₹{preview.over_budget_by} above your budget</p>
      )}
      <p className="text-sm">To {preview.delivery_address}</p>
      {preview.requires_reconfirmation && (
        <p className="text-sm">This is a big order, so Genie will ask you twice.</p>
      )}
      {active && (
        <div className="mt-3 flex gap-2">
          <button className="button flex-1" onClick={onConfirm}>
            Confirm
          </button>
          <button className="button-quiet border-leaf-900 bg-transparent px-6 text-leaf-900 hover:bg-white" onClick={onEdit}>
            Edit
          </button>
        </div>
      )}
    </section>
  );
}
