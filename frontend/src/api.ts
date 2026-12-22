const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export function getStoredToken(): string | null {
  return localStorage.getItem("twiggy_token");
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem("twiggy_token", token);
  } else {
    localStorage.removeItem("twiggy_token");
  }
}

export class ApiError extends Error {
  status: number;
  code?: string;
  details?: Record<string, unknown>;

  constructor(status: number, message: string, code?: string, details?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) {
    return undefined as T;
  }

  let data: any = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    const errObj = data?.detail?.error ?? data?.error;
    const message =
      errObj?.message ??
      (typeof data?.detail === "string" ? data.detail : null) ??
      `Request failed (${res.status})`;
    throw new ApiError(res.status, message, errObj?.code, errObj?.details);
  }

  return data as T;
}

// ---- Shared types ----

export interface User {
  id: string;
  name: string;
  email: string;
  is_eval_user: boolean;
  created_at: string;
}

export interface Profile {
  user_id: string;
  name: string;
  email: string;
  city: string;
  diet: "veg" | "jain" | "eggetarian" | "nonveg";
  allergens: string[];
  allergens_raw: string[];
  default_budget: number | null;
  default_budget_paise: number | null;
  default_address_id: string | null;
}

export interface Address {
  id: string;
  label: string;
  address_line: string;
  city: string;
  lat: number | null;
  lng: number | null;
  is_default: boolean;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  declared_allergens: string[];
  spice_level: number;
  price_inr: number;
  price_paise: number;
  rating: number;
  prep_minutes: number;
  estimated_travel_minutes: number;
  delivery_eta_minutes: number;
  orderable: boolean;
  exclusion_reasons?: string[];
}

export interface Restaurant {
  id: string;
  name: string;
  cuisine: string;
  city: string;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  matching_dish_count?: number;
  orderable?: boolean;
  dishes?: Dish[];
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  quantity: number;
  unit_price_paise: number;
  unit_price_inr: number;
  line_total_paise: number;
  line_total_inr: number;
  veg_type: string;
  jain_friendly: boolean;
  declared_allergens: string[];
  prep_minutes: number;
  orderable: boolean;
  invalid_reasons: string[];
}

export interface Cart {
  cart_id: string;
  version: number;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  total_quantity: number;
  subtotal_paise: number;
  subtotal_inr: number;
  total_paise: number;
  total_inr: number;
  budget_paise: number | null;
  budget_inr: number | null;
  remaining_budget_paise: number | null;
  remaining_budget_inr: number | null;
  eta: { delivery_eta_minutes: number; prep_minutes: number; estimated_travel_minutes: number } | null;
  is_valid: boolean;
  invalid_items: any[];
  budget_exceeded: boolean;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_name: string;
  items: CartItem[];
  total_inr: number;
  total_paise: number;
  delivery_address: { label: string; address_line: string; city: string };
  delivery_eta_minutes: number;
  requires_additional_confirmation: boolean;
}

export interface Order {
  order_id: string;
  status: string;
  next_status: string | null;
  cancellable: boolean;
  restaurant_id: string;
  restaurant_name: string | null;
  items: Array<{
    dish_id: string;
    dish_name: string;
    quantity: number;
    unit_price_inr: number;
    line_total_inr: number;
  }>;
  total_inr: number;
  total_paise: number;
  delivery_address: { label: string; address_line: string; city: string } | null;
  eta_minutes: number;
  history: Array<{ previous_status: string | null; status: string; message: string; timestamp: string }>;
  created_at: string;
  updated_at: string;
  simulated: boolean;
}

export interface ToolTrace {
  tool: string;
  arguments: Record<string, unknown>;
  status: "success" | "error";
  duration_ms: number;
  error_code?: string | null;
  summary: string;
}

export interface Recommendation {
  restaurant_id: string;
  restaurant_name: string;
  dish_id: string;
  dish_name: string;
  price_inr: number;
  eta_minutes: number;
  veg_type: string;
  spice_level: number;
}

export interface ChatConversation {
  conversation_id: string;
  agent_state: string;
  has_pending_confirmation: boolean;
  has_pending_high_value_challenge: boolean;
  created_at: string;
  updated_at: string;
  messages?: Array<{
    id: string;
    role: "user" | "assistant";
    content: string;
    tool_trace: ToolTrace[];
    created_at: string;
  }>;
}

export interface ChatMessageResponse {
  conversation_id: string;
  user_message_id: string;
  assistant_message_id: string;
  response: string;
  agent_state: string;
  tool_trace: ToolTrace[];
  recommendations: Recommendation[];
  cart_summary: Cart | null;
  confirmation_summary: {
    restaurant_name?: string;
    items?: CartItem[];
    total_inr?: number;
    delivery_eta_minutes?: number;
    requires_additional_confirmation?: boolean;
  } | null;
  order_result: Order | null;
  error: string | null;
}

export const SUPPORTED_CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
] as const;

export const COMMON_ALLERGENS = [
  "peanut",
  "dairy",
  "gluten",
  "soy",
  "tree_nut",
  "egg",
  "shellfish",
] as const;

export interface SSEEvent {
  event: string;
  data: any;
}

export async function streamSSE(
  path: string,
  options: {
    method?: "GET" | "POST";
    body?: string;
    signal?: AbortSignal;
    onEvent: (ev: SSEEvent) => void;
  }
): Promise<void> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    Accept: "text/event-stream",
  };
  if (options.body) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body,
    signal: options.signal,
  });

  if (!res.ok || !res.body) {
    throw new ApiError(res.status, `Stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of part.split("\n")) {
        if (line.startsWith(":")) continue; // heartbeat
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length > 0) {
        const raw = dataLines.join("\n");
        try {
          options.onEvent({ event: eventName, data: JSON.parse(raw) });
        } catch {
          options.onEvent({ event: eventName, data: raw });
        }
      }
    }
  }
}
