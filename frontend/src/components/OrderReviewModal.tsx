import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, MapPin, Phone, ShieldCheck, X } from "lucide-react";
import { Address, apiRequest, OrderPreview } from "../api";
import { useAuth } from "../AuthContext";

interface OrderReviewModalProps {
  preview: OrderPreview;
  onClose: () => void;
  onPlaced?: (orderId: string) => void;
}

export function OrderReviewModal({ preview, onClose, onPlaced }: OrderReviewModalProps) {
  const { user, refreshCart } = useAuth();
  const navigate = useNavigate();
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [highValueChallenge, setHighValueChallenge] = useState<string | null>(null);

  const [addresses, setAddresses] = useState<Address[]>([]);
  const [selectedAddressId, setSelectedAddressId] = useState<string>("");
  const [contactName, setContactName] = useState(user?.name ?? "");
  const [contactPhone, setContactPhone] = useState("");
  const [instructions, setInstructions] = useState("");

  useEffect(() => {
    void apiRequest<Address[]>("/api/addresses")
      .then((list) => {
        setAddresses(list);
        const def = list.find((a) => a.is_default) ?? list[0];
        if (def) setSelectedAddressId(def.id);
      })
      .catch(() => undefined);
  }, []);

  const selectedAddress = addresses.find((a) => a.id === selectedAddressId);

  const handleConfirm = async () => {
    if (placing) return;
    if (contactPhone.length > 0 && contactPhone.length !== 10) {
      setError("Please enter a valid 10-digit phone number.");
      return;
    }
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
      className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-labelledby="order-review-title"
    >
      <div className="w-full max-w-lg rounded-2xl bg-white p-6 space-y-4 shadow-xl border border-[#E7E5E4] my-6">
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
        <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3.5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#292524] flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5 text-[#F97316]" /> Delivery address
            </span>
            <button
              type="button"
              onClick={() => {
                onClose();
                navigate("/profile");
              }}
              className="text-[11px] font-semibold text-[#EA580C] hover:underline"
            >
              {addresses.length > 0 ? "Manage / Add" : "+ Add address"}
            </button>
          </div>
          {addresses.length > 0 ? (
            <select
              value={selectedAddressId}
              onChange={(e) => setSelectedAddressId(e.target.value)}
              className="w-full rounded-lg border border-[#E7E5E4] bg-white px-2.5 py-2 text-xs text-[#292524]"
            >
              {addresses.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label} — {a.address_line}, {a.city}
                </option>
              ))}
            </select>
          ) : (
            <p className="text-xs text-[#78716C]">
              {preview.delivery_address.label}: {preview.delivery_address.address_line},{" "}
              {preview.delivery_address.city}
            </p>
          )}
          {selectedAddress && (
            <p className="text-[11px] text-[#78716C]">
              Delivering to: {selectedAddress.address_line}, {selectedAddress.city}
            </p>
          )}
        </div>

        {/* Receiver & Delivery Instructions */}
        <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3.5 space-y-2.5">
          <p className="text-xs font-bold text-[#292524] flex items-center gap-1.5">
            <Phone className="h-3.5 w-3.5 text-[#F97316]" /> Receiver &amp; delivery instructions
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <input
              value={contactName}
              onChange={(e) => setContactName(e.target.value)}
              placeholder="Receiver name"
              className="rounded-lg border border-[#E7E5E4] bg-white px-2.5 py-1.5 text-xs"
            />
            <input
              type="tel"
              inputMode="numeric"
              maxLength={10}
              pattern="[0-9]{10}"
              value={contactPhone}
              onChange={(e) => setContactPhone(e.target.value.replace(/\D/g, "").slice(0, 10))}
              placeholder="10-digit phone number"
              className="rounded-lg border border-[#E7E5E4] bg-white px-2.5 py-1.5 text-xs"
            />
          </div>
          <input
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder="Delivery instructions (e.g. Ring bell, Leave at gate, Avoid calling)"
            className="w-full rounded-lg border border-[#E7E5E4] bg-white px-2.5 py-1.5 text-xs"
          />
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

        {/* Bill Details */}
        <div className="space-y-1 text-xs text-[#78716C]">
          <div className="flex justify-between">
            <span>Item total</span>
            <span>₹{preview.total_inr}</span>
          </div>
          <div className="flex justify-between">
            <span>Estimated delivery</span>
            <span className="font-medium text-[#292524]">{preview.delivery_eta_minutes} min</span>
          </div>
          <div className="flex justify-between">
            <span>Delivery fee (simulated)</span>
            <span className="text-[#16A34A] font-medium">FREE</span>
          </div>
          <div className="flex justify-between text-base font-bold text-[#292524] pt-1.5 border-t border-[#E7E5E4]">
            <span>To pay</span>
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
            disabled={placing || (contactPhone.length > 0 && contactPhone.length !== 10)}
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
