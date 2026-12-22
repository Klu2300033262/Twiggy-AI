import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, MapPin, ShieldCheck, X } from "lucide-react";
import { apiRequest, OrderPreview } from "../api";
import { useAuth } from "../AuthContext";

interface OrderReviewModalProps {
  preview: OrderPreview;
  onClose: () => void;
  onPlaced?: (orderId: string) => void;
}

export function OrderReviewModal({ preview, onClose, onPlaced }: OrderReviewModalProps) {
  const { refreshCart } = useAuth();
  const navigate = useNavigate();
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [highValueChallenge, setHighValueChallenge] = useState<string | null>(null);

  const handleConfirm = async () => {
    if (placing) return;
    setPlacing(true);
    setError(null);
    try {
      const payload: Record<string, string> = {
        confirmation_id: preview.confirmation_id,
      };
      if (highValueChallenge) {
        payload.high_value_challenge_id = highValueChallenge;
      }

      const res = await apiRequest<{
        order_id?: string;
        status?: string;
        high_value_challenge_id?: string;
        message?: string;
      }>("/api/orders/place", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      if (res.status === "HIGH_VALUE_CONFIRMATION_REQUIRED" && res.high_value_challenge_id) {
        setHighValueChallenge(res.high_value_challenge_id);
        setPlacing(false);
        return;
      }

      if (res.order_id) {
        await refreshCart();
        onClose();
        if (onPlaced) {
          onPlaced(res.order_id);
        } else {
          navigate(`/orders/${res.order_id}`);
        }
      }
    } catch (err: any) {
      setError(err?.message ?? "Could not place order. Please review your cart again.");
    } finally {
      setPlacing(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="order-review-title"
    >
      <div className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4 shadow-xl border border-[#E7E5E4]">
        <div className="flex items-center justify-between">
          <h2 id="order-review-title" className="text-lg font-bold text-[#292524]">
            Order review
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-[#78716C] hover:bg-[#FAF9F7]"
            aria-label="Close review"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Delivery address */}
        <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3 flex items-start justify-between gap-2">
          <div className="flex items-start gap-2 min-w-0">
            <MapPin className="h-4 w-4 text-[#F97316] shrink-0 mt-0.5" />
            <div className="min-w-0">
              <p className="text-xs font-semibold text-[#292524]">
                {preview.delivery_address.label}
              </p>
              <p className="text-xs text-[#78716C] truncate">
                {preview.delivery_address.address_line}, {preview.delivery_address.city}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              onClose();
              navigate("/profile");
            }}
            className="text-[11px] font-semibold text-[#EA580C] hover:underline shrink-0"
          >
            Change
          </button>
        </div>

        {/* Items */}
        <div className="space-y-2 border-y border-[#E7E5E4] py-3">
          <p className="text-xs font-semibold text-[#78716C]">{preview.restaurant_name}</p>
          {preview.items.map((item) => (
            <div key={item.id} className="flex justify-between text-sm text-[#292524]">
              <span>
                {item.quantity}x {item.dish_name}
              </span>
              <span className="font-semibold">₹{item.line_total_inr}</span>
            </div>
          ))}
        </div>

        <div className="space-y-1.5 text-sm">
          <div className="flex justify-between text-xs text-[#78716C]">
            <span>Estimated delivery</span>
            <span className="font-medium text-[#292524]">{preview.delivery_eta_minutes} min</span>
          </div>
          <div className="flex justify-between text-base font-bold text-[#292524]">
            <span>Total</span>
            <span>₹{preview.total_inr}</span>
          </div>
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-[#16A34A] bg-emerald-50 border border-emerald-100 rounded-lg px-3 py-2">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
          <span>Dietary, allergen &amp; budget guardrails verified by backend.</span>
        </div>

        {highValueChallenge && (
          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 flex items-start gap-2 text-xs text-amber-900">
            <AlertTriangle className="h-4 w-4 text-[#D97706] shrink-0 mt-0.5" />
            <span>
              This order exceeds <strong>₹2,000</strong>. Please click below again to confirm this
              high-value simulated order.
            </span>
          </div>
        )}

        {error && (
          <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-[#DC2626]">
            {error}
          </div>
        )}

        <p className="text-[11px] text-[#78716C]">
          Simulated order — no real payment will be processed.
        </p>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={onClose}
            className="flex-1 rounded-xl border border-[#E7E5E4] py-2.5 text-sm font-medium text-[#292524] hover:bg-[#FAF9F7]"
          >
            Back to cart
          </button>
          <button
            type="button"
            disabled={placing}
            onClick={() => void handleConfirm()}
            className="flex-1 rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white py-2.5 text-sm font-semibold transition"
          >
            {placing
              ? "Placing..."
              : highValueChallenge
              ? "Confirm high-value order"
              : "Confirm order"}
          </button>
        </div>
      </div>
    </div>
  );
}
