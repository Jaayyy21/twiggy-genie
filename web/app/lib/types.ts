// The shapes the API returns. See backend/app/schemas.py.

export type Profile = {
  email: string;
  name: string;
  city: string;
  address: string;
  diet: string;
  allergens: string[];
  unverified_allergens: string[];
  default_budget: number | null;
};

export type Restaurant = {
  restaurant_id: string;
  name: string;
  cuisine: string;
  city: string;
  rating: number;
  is_open: boolean;
  in_your_city: boolean;
  open_hours: string;
};

export type Dish = {
  dish_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  spice_level: number;
  allergens: string[];
  price: number;
  allowed: boolean;
  blocked_reason: string | null;
};

export type CartLine = {
  dish_id: string;
  name: string;
  quantity: number;
  line_total: number;
  allowed: boolean;
  blocked_reason: string | null;
};

export type Cart = {
  restaurant: Restaurant | null;
  items: CartLine[];
  total: number;
  eta_minutes: number | null;
  over_budget_by: number;
  delivery_address: string;
  extra_allergens: string[];
  stricter_diet: string | null;
};

export type Preview = Cart & {
  confirmation_id: string;
  requires_reconfirmation: boolean;
};

export type Order = {
  order_id: string;
  status: string;
  can_cancel: boolean;
  restaurant_name: string;
  total: number;
  eta_minutes: number;
  items: { dish_id: string; name: string; quantity: number }[];
  timeline: { status: string; at: string }[];
};

export type ToolStep = {
  tool: string;
  arguments: Record<string, unknown>;
  ok: boolean;
  result: string;
  ms: number;
};

export type ChatEvent =
  | { type: "session"; session_id: string }
  | { type: "thinking" }
  | { type: "text"; text: string }
  | ({ type: "tool" } & ToolStep)
  | { type: "cart"; cart: Cart | null }
  | { type: "preview"; preview: Preview }
  | { type: "order"; order: Order }
  | { type: "done"; text: string; failed: boolean };

export type SavedMessage = {
  role: "user" | "assistant";
  content: string;
  tool_trace: ToolStep[] | null;
};

export type ApiToken = {
  id: string;
  label: string;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
};
