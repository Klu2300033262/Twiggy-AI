import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, Clock } from "lucide-react";
import { apiRequest, Order, streamSSE } from "../api";
import { AppShell } from "../components/AppShell";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void apiRequest<Order[]>("/api/orders")
      .then(setOrders)
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell>
      <div className="p-5 lg:p-8 max-w-3xl mx-auto space-y-5">
        <h1 className="text-2xl font-bold text-[#292524]">My orders</h1>
        {loading ? (
          <div className="h-32 rounded-2xl bg-white border border-[#E7E5E4] animate-pulse" />
        ) : orders.length === 0 ? (
          <div className="rounded-2xl bg-white border border-[#E7E5E4] p-10 text-center space-y-2">
            <p className="font-semibold text-[#292524]">No orders yet</p>
            <Link to="/genie" className="text-sm font-semibold text-[#EA580C] hover:underline">
              Ask Genie to find something delicious
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {orders.map((o) => (
              <Link
                key={o.order_id}
                to={`/orders/${o.order_id}`}
                className="block rounded-2xl bg-white border border-[#E7E5E4] hover:border-[#F97316] p-5 transition"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="font-bold text-[#292524]">{o.restaurant_name ?? o.restaurant_id}</p>
                    <p className="text-xs text-[#78716C] mt-0.5">
                      {o.items.map((i) => `${i.quantity}x ${i.dish_name}`).join(", ")}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="font-bold text-[#292524]">₹{o.total_inr}</p>
                    <span className="inline-block mt-1 rounded-full bg-orange-50 text-[#EA580C] text-[11px] font-semibold px-2.5 py-0.5">
                      {o.status}
                    </span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}

export function OrderDetailPage() {
  const { orderId } = useParams<{ orderId: string }>();
  const [order, setOrder] = useState<Order | null>(null);
  const [liveStatus, setLiveStatus] = useState<"connecting" | "live" | "closed">("connecting");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLiveStatus("connecting");

    streamSSE(`/api/orders/${orderId}/stream`, {
      method: "GET",
      signal: controller.signal,
      onEvent: ({ event, data }) => {
        if (event === "order_status") {
          setOrder(data as Order);
          setLiveStatus(
            data.status === "DELIVERED" || data.status === "CANCELLED" ? "closed" : "live"
          );
        }
      },
    }).catch(() => {
      if (!controller.signal.aborted) {
        setLiveStatus("closed");
        void apiRequest<Order>(`/api/orders/${orderId}/track`)
          .then(setOrder)
          .catch((err: any) => setError(err?.message ?? "Could not load order"));
      }
    });

    return () => controller.abort();
  }, [orderId]);

  const handleCancel = async () => {
    setBusy(true);
    try {
      const updated = await apiRequest<Order>(`/api/orders/${orderId}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Cancelled from order tracking page" }),
      });
      setOrder(updated);
    } catch (err: any) {
      setError(err?.message ?? "Could not cancel order");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppShell>
      <div className="p-5 lg:p-8 max-w-3xl mx-auto space-y-5">
        <Link to="/orders" className="text-sm text-[#78716C] hover:text-[#292524]">
          ← Back to My orders
        </Link>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-3.5 text-sm text-[#DC2626]">
            {error}
          </div>
        )}

        {order && (
          <div className="rounded-2xl bg-white border border-[#E7E5E4] p-6 space-y-6">
            <div className="flex items-start justify-between">
              <div>
                <h1 className="text-xl font-bold text-[#292524]">{order.restaurant_name}</h1>
                <p className="text-xs text-[#78716C] font-mono mt-0.5">{order.order_id}</p>
              </div>
              <div className="flex items-center gap-2">
                {liveStatus === "live" && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 text-[#16A34A] px-2.5 py-0.5 text-[11px] font-semibold">
                    ● Live
                  </span>
                )}
                <span className="rounded-full bg-orange-50 text-[#EA580C] px-3 py-1 text-xs font-semibold">
                  {order.status}
                </span>
              </div>
            </div>

            {order.status !== "CANCELLED" && (
              <div className="grid grid-cols-5 gap-2">
                {STEPS.map((s) => {
                  const done = STEPS.indexOf(order.status) >= STEPS.indexOf(s);
                  return (
                    <div key={s} className="text-center space-y-1">
                      <div
                        className={`mx-auto h-7 w-7 rounded-full flex items-center justify-center ${
                          done ? "bg-[#16A34A] text-white" : "bg-[#FAF9F7] border border-[#E7E5E4] text-[#78716C]"
                        }`}
                      >
                        {done ? <CheckCircle2 className="h-4 w-4" /> : <Clock className="h-3.5 w-3.5" />}
                      </div>
                      <p className="text-[10px] font-medium text-[#78716C]">{s.replace(/_/g, " ")}</p>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="border-t border-[#E7E5E4] pt-4 space-y-2">
              {order.items.map((i) => (
                <div key={i.dish_id} className="flex justify-between text-sm">
                  <span>
                    {i.quantity}x {i.dish_name}
                  </span>
                  <span className="font-semibold">₹{i.line_total_inr}</span>
                </div>
              ))}
              <div className="flex justify-between text-base font-bold pt-2 border-t border-[#E7E5E4]">
                <span>Total (Simulated)</span>
                <span>₹{order.total_inr}</span>
              </div>
            </div>

            {order.cancellable && (
              <button
                type="button"
                disabled={busy}
                onClick={handleCancel}
                className="rounded-xl border border-red-200 bg-red-50 hover:bg-red-100 text-[#DC2626] text-xs font-semibold px-4 py-2 transition"
              >
                {busy ? "Cancelling..." : "Cancel order"}
              </button>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
