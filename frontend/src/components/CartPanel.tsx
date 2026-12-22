import { useState } from "react";
import { Check, Minus, Plus, Trash2 } from "lucide-react";
import { apiRequest, Cart, OrderPreview } from "../api";
import { useAuth } from "../AuthContext";
import { OrderReviewModal } from "./OrderReviewModal";

interface CartPanelProps {
  onReviewOrder?: (preview?: OrderPreview) => void;
  onError?: (msg: string) => void;
}

export function CartPanel({ onReviewOrder, onError }: CartPanelProps) {
  const { cart, profile, activeBudgetInr, setCart, refreshCart } = useAuth();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [internalPreview, setInternalPreview] = useState<OrderPreview | null>(null);

  const effectiveBudget = activeBudgetInr ?? profile?.default_budget ?? cart?.budget_inr ?? null;
  const totalInr = cart?.total_inr ?? 0;
  const remaining = effectiveBudget !== null ? Math.max(0, effectiveBudget - totalInr) : null;
  const pct =
    effectiveBudget !== null && effectiveBudget > 0
      ? Math.min(100, Math.round((totalInr / effectiveBudget) * 100))
      : 0;

  const handleQty = async (itemId: string, nextQty: number) => {
    setBusyId(itemId);
    setLocalError(null);
    try {
      const updated = await apiRequest<Cart>(`/api/cart/items/${itemId}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity: nextQty }),
      });
      setCart(updated);
    } catch (err: any) {
      const msg = err?.message ?? "Could not update quantity.";
      setLocalError(msg);
      onError?.(msg);
    } finally {
      setBusyId(null);
    }
  };

  const handleRemove = async (itemId: string) => {
    setBusyId(itemId);
    setLocalError(null);
    try {
      const updated = await apiRequest<Cart>(`/api/cart/items/${itemId}`, {
        method: "DELETE",
      });
      setCart(updated);
    } catch (err: any) {
      setLocalError(err?.message ?? "Could not remove item.");
    } finally {
      setBusyId(null);
    }
  };

  const handleClear = async () => {
    setBusyId("clear");
    setLocalError(null);
    try {
      const updated = await apiRequest<Cart>("/api/cart", { method: "DELETE" });
      setCart(updated);
    } catch (err: any) {
      setLocalError(err?.message ?? "Could not clear cart.");
    } finally {
      setBusyId(null);
    }
  };

  const handleReview = async () => {
    setReviewing(true);
    setLocalError(null);
    try {
      const preview = await apiRequest<OrderPreview>("/api/orders/preview", { method: "POST" });
      if (onReviewOrder) {
        onReviewOrder(preview);
      } else {
        setInternalPreview(preview);
      }
    } catch (err: any) {
      const msg = err?.message ?? "Could not preview order.";
      setLocalError(msg);
      onError?.(msg);
      await refreshCart();
    } finally {
      setReviewing(false);
    }
  };

  const dietDisplay =
    profile?.diet === "veg"
      ? "Vegetarian"
      : profile?.diet === "jain"
      ? "Jain-friendly"
      : profile?.diet === "eggetarian"
      ? "Eggetarian"
      : "Non-vegetarian";

  return (
    <div className="flex flex-col h-full justify-between">
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-[#292524]">Your cart</h2>
          <span className="text-xs text-[#78716C]">
            {cart?.total_quantity ?? 0} {(cart?.total_quantity ?? 0) === 1 ? "item" : "items"}
          </span>
        </div>

        {/* Active Budget Card */}
        {effectiveBudget !== null && (
          <div className="rounded-xl bg-emerald-50 border border-emerald-100 p-3 space-y-2">
            <div className="flex items-center justify-between text-xs font-semibold text-[#16A34A]">
              <span>Active budget: ₹{effectiveBudget}</span>
            </div>
            <div className="h-1.5 w-full rounded-full bg-emerald-100 overflow-hidden">
              <div
                className="h-full rounded-full bg-[#16A34A] transition-all"
                style={{ width: `${pct}%` }}
              />
            </div>
            <p className="text-xs text-[#16A34A]">
              {remaining !== null ? `₹${remaining} remaining` : ""}
            </p>
          </div>
        )}

        {localError && (
          <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-[#DC2626]">
            {localError}
          </div>
        )}

        {/* Items */}
        {!cart || cart.items.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#E7E5E4] p-6 text-center">
            <p className="text-sm font-medium text-[#292524]">Your cart is empty</p>
            <p className="text-xs text-[#78716C] mt-1">
              Ask Genie or browse Discover to add dishes.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-xs font-medium text-[#78716C]">{cart.restaurant_name}</p>
              <button
                type="button"
                onClick={handleClear}
                disabled={busyId === "clear"}
                className="text-[11px] text-[#78716C] hover:text-[#DC2626] flex items-center gap-1"
              >
                <Trash2 className="h-3 w-3" /> Clear
              </button>
            </div>
            {cart.items.map((item) => (
              <div key={item.id} className="space-y-2 pb-3 border-b border-[#E7E5E4]">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-semibold text-[#292524] leading-snug">
                    {item.dish_name}
                  </p>
                  <span className="text-sm font-semibold text-[#292524] shrink-0">
                    ₹{item.line_total_inr}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <div className="inline-flex items-center rounded-lg border border-orange-200 bg-orange-50/60">
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() =>
                        item.quantity <= 1 ? handleRemove(item.id) : handleQty(item.id, item.quantity - 1)
                      }
                      className="px-2.5 py-1 text-[#EA580C] hover:bg-orange-100 rounded-l-lg"
                      aria-label="Decrease quantity"
                    >
                      <Minus className="h-3 w-3" />
                    </button>
                    <span className="px-3 text-xs font-semibold text-[#292524]">{item.quantity}</span>
                    <button
                      type="button"
                      disabled={busyId === item.id}
                      onClick={() => handleQty(item.id, item.quantity + 1)}
                      className="px-2.5 py-1 text-[#EA580C] hover:bg-orange-100 rounded-r-lg"
                      aria-label="Increase quantity"
                    >
                      <Plus className="h-3 w-3" />
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRemove(item.id)}
                    className="text-[11px] text-[#78716C] hover:text-[#DC2626]"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}

            {cart.eta && (
              <div className="flex items-center justify-between text-xs text-[#78716C] pt-1">
                <span>Estimated delivery</span>
                <span className="font-medium text-[#292524]">{cart.eta.delivery_eta_minutes} min</span>
              </div>
            )}

            <div className="flex items-center justify-between pt-2">
              <span className="text-sm font-semibold text-[#292524]">Total</span>
              <span className="text-lg font-extrabold text-[#292524]">₹{cart.total_inr}</span>
            </div>

            <button
              type="button"
              disabled={reviewing || !cart.is_valid}
              onClick={handleReview}
              className="w-full rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white font-semibold text-sm py-3 transition shadow-sm"
            >
              {reviewing ? "Preparing preview..." : "Review order"}
            </button>
          </div>
        )}

        {/* Dietary preferences summary */}
        <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3.5 space-y-1">
          <p className="text-xs font-semibold text-[#292524] flex items-center gap-1.5">
            <Check className="h-3.5 w-3.5 text-[#16A34A]" />
            Dietary preferences
          </p>
          <p className="text-xs text-[#16A34A]">{dietDisplay}</p>
          {profile?.allergens && profile.allergens.length > 0 ? (
            <p className="text-xs text-[#16A34A]">
              No declared {profile.allergens.join(", ")} ingredients
            </p>
          ) : (
            <p className="text-xs text-[#78716C]">No allergen exclusions set</p>
          )}
        </div>
      </div>

      <p className="text-center text-[11px] text-[#78716C] pt-6">Simulated food delivery</p>

      {internalPreview && (
        <OrderReviewModal
          preview={internalPreview}
          onClose={() => setInternalPreview(null)}
        />
      )}
    </div>
  );
}
