import type { ToolStep } from "../lib/types";

const DOING: Record<string, string> = {
  search_restaurants: "Searched restaurants",
  get_menu: "Read a menu",
  add_to_cart: "Added to the cart",
  update_cart_item: "Changed a quantity",
  clear_cart: "Emptied the cart",
  view_cart: "Looked at the cart",
  preview_order: "Checked the order",
  place_order: "Placed the order",
  track_order: "Checked the order status",
  cancel_order: "Cancelled the order",
};

function describe(step: ToolStep): string {
  if (!step.ok) return `${step.tool} was refused`;
  return DOING[step.tool] ?? step.tool;
}

/** What Genie did, in plain words. Each line opens to the exact MCP call and result. */
export function ToolTrace({ steps }: { steps: ToolStep[] }) {
  if (!steps.length) return null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer py-1 text-leaf-700">
        {steps.length} {steps.length === 1 ? "step" : "steps"}: {describe(steps[steps.length - 1])}
      </summary>
      <ol className="mt-1 space-y-1 border-l-2 border-leaf-200 pl-3">
        {steps.map((step, index) => (
          <li key={index}>
            <details>
              <summary className={`cursor-pointer py-0.5 ${step.ok ? "" : "text-chilli"}`}>
                {describe(step)} <span className="opacity-70">({step.ms} ms)</span>
              </summary>
              <pre className="max-h-60 overflow-auto rounded bg-leaf-50 p-2 text-xs whitespace-pre-wrap">
                {step.tool}({JSON.stringify(step.arguments)}){"\n\n"}
                {step.result}
              </pre>
            </details>
          </li>
        ))}
      </ol>
    </details>
  );
}
