import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, Copy, MapPin, Minus, Phone, Plus, Trash2, Users } from "lucide-react";
import { Address, apiRequest, Dish, Restaurant, streamSSE } from "../api";
import { useAuth } from "../AuthContext";
import { AppShell } from "../components/AppShell";

interface GroupItem {
  id: string;
  user_id: string;
  user_name: string;
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price_inr: number;
  line_total_inr: number;
}

interface GroupSummary {
  group_id: string;
  name: string;
  host_user_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  cart_version: number;
  budget_inr: number;
  total_inr: number;
  remaining_budget_inr: number;
  final_order_id?: string | null;
  invite_token?: string;
  members: Array<{ user_id: string; name: string; role: string; subtotal_inr: number }>;
  items: GroupItem[];
}

interface GroupPreview {
  confirmation_id: string;
  expires_at: string;
  group: GroupSummary;
  requires_additional_confirmation: boolean;
}

export function GroupsPage() {
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [name, setName] = useState("");
  const [restaurantId, setRestaurantId] = useState("");
  const [budget, setBudget] = useState("1000");
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  const load = async () => {
    try {
      const [gs, rs] = await Promise.all([
        apiRequest<GroupSummary[]>("/api/groups"),
        apiRequest<{ restaurants: Restaurant[] }>("/api/restaurants/search?page_size=20"),
      ]);
      setGroups(gs);
      setRestaurants(rs.restaurants);
      if (rs.restaurants[0] && !restaurantId) setRestaurantId(rs.restaurants[0].id);
    } catch (err: any) {
      setError(err?.message ?? "Could not load groups");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiRequest<GroupSummary>("/api/groups", {
        method: "POST",
        body: JSON.stringify({ name, restaurant_id: restaurantId, budget: Number(budget) }),
      });
      navigate(`/groups/${created.group_id}`, { state: { inviteToken: created.invite_token } });
    } catch (err: any) {
      setError(err?.message ?? "Could not create group");
    }
  };

  return (
    <AppShell>
      <div className="p-5 lg:p-8 max-w-4xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-[#292524]">Group orders</h1>
          <p className="text-sm text-[#78716C]">
            Order together from one restaurant with a shared budget and individual diet guardrails.
          </p>
        </div>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-[#DC2626]">
            {error}
          </div>
        )}

        <form onSubmit={handleCreate} className="rounded-2xl bg-white border border-[#E7E5E4] p-5 space-y-4 overflow-hidden">
          <h2 className="text-base font-bold text-[#292524]">Start a new group order</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 min-w-0">
            <div className="min-w-0">
              <label className="block text-xs font-medium text-[#78716C] mb-1">Group name</label>
              <input
                required
                placeholder="e.g. Team Lunch"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full min-w-0 rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3 py-2 text-sm"
              />
            </div>
            <div className="min-w-0">
              <label className="block text-xs font-medium text-[#78716C] mb-1">Restaurant</label>
              <select
                value={restaurantId}
                onChange={(e) => setRestaurantId(e.target.value)}
                required
                className="w-full min-w-0 rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3 py-2 text-sm"
              >
                {restaurants.length === 0 && <option value="">No open restaurants</option>}
                {restaurants.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} ({r.cuisine})
                  </option>
                ))}
              </select>
            </div>
            <div className="min-w-0">
              <label className="block text-xs font-medium text-[#78716C] mb-1">Shared budget (₹)</label>
              <input
                type="number"
                min={100}
                required
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                placeholder="1000"
                className="w-full min-w-0 rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3 py-2 text-sm"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={!name.trim() || !restaurantId}
            className="rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white text-sm font-semibold px-5 py-2.5"
          >
            Create group
          </button>
        </form>

        <div className="space-y-3">
          {groups.map((g) => (
            <Link
              key={g.group_id}
              to={`/groups/${g.group_id}`}
              className="block rounded-2xl bg-white border border-[#E7E5E4] hover:border-[#F97316] p-4 transition"
            >
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-bold text-[#292524] truncate">{g.name}</p>
                  <p className="text-xs text-[#78716C]">
                    {g.restaurant_name} · {g.members.length} members
                  </p>
                </div>
                <div className="text-right shrink-0">
                  <p className="font-bold text-[#292524]">
                    ₹{g.total_inr} / ₹{g.budget_inr}
                  </p>
                  <span className="inline-block mt-1 rounded-full bg-orange-50 text-[#EA580C] text-[11px] font-semibold px-2.5 py-0.5">
                    {g.status}
                  </span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      </div>
    </AppShell>
  );
}

export function GroupDetailPage() {
  const { groupId } = useParams<{ groupId: string }>();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [group, setGroup] = useState<GroupSummary | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [inviteLink, setInviteLink] = useState<string | null>(null);
  const [live, setLive] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [preview, setPreview] = useState<GroupPreview | null>(null);
  const [placing, setPlacing] = useState(false);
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

  const selectedAddress = addresses.find((a) => a.id === selectedAddressId) ?? null;

  const isHost = Boolean(group && user && group.host_user_id === user.id);

  // Load initial group + subscribe to live SSE stream
  useEffect(() => {
    if (!groupId) return;
    const controller = new AbortController();

    apiRequest<GroupSummary>(`/api/groups/${groupId}`)
      .then((g) => {
        setGroup(g);
        return apiRequest<{ eligible_dishes: Dish[] }>(
          `/api/restaurants/${g.restaurant_id}/menu`
        );
      })
      .then((m) => setMenu(m.eligible_dishes))
      .catch((err: any) => setError(err?.message ?? "Could not load group"));

    streamSSE(`/api/groups/${groupId}/stream`, {
      method: "GET",
      signal: controller.signal,
      onEvent: ({ event, data }) => {
        if (event === "group_snapshot" || event === "cart_updated") {
          setGroup(data as GroupSummary);
          setLive(true);
        }
      },
    }).catch(() => {
      if (!controller.signal.aborted) setLive(false);
    });

    return () => controller.abort();
  }, [groupId]);

  const handleRegenerate = async () => {
    try {
      const res = await apiRequest<{ invite_token: string }>(`/api/groups/${groupId}/invite`, {
        method: "POST",
      });
      setInviteLink(`${window.location.origin}/group/join/${res.invite_token}`);
    } catch (err: any) {
      setError(err?.message ?? "Could not generate invite link");
    }
  };

  const handleAddDish = async (dishId: string) => {
    setBusyId(dishId);
    setError(null);
    try {
      const updated = await apiRequest<GroupSummary>(`/api/groups/${groupId}/cart/items`, {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      });
      setGroup(updated);
    } catch (err: any) {
      setError(err?.message ?? "Could not add dish to group cart");
    } finally {
      setBusyId(null);
    }
  };

  const handleUpdateQty = async (itemId: string, nextQty: number) => {
    setBusyId(itemId);
    setError(null);
    try {
      const updated = await apiRequest<GroupSummary>(
        `/api/groups/${groupId}/cart/items/${itemId}`,
        { method: "PATCH", body: JSON.stringify({ quantity: nextQty }) }
      );
      setGroup(updated);
    } catch (err: any) {
      setError(err?.message ?? "Could not update quantity");
    } finally {
      setBusyId(null);
    }
  };

  const handleRemoveItem = async (itemId: string) => {
    setBusyId(itemId);
    setError(null);
    try {
      const updated = await apiRequest<GroupSummary>(
        `/api/groups/${groupId}/cart/items/${itemId}`,
        { method: "DELETE" }
      );
      setGroup(updated);
    } catch (err: any) {
      setError(err?.message ?? "Could not remove item");
    } finally {
      setBusyId(null);
    }
  };

  const handleReviewGroup = async () => {
    setBusyId("preview");
    setError(null);
    setHighValueChallenge(null);
    try {
      const p = await apiRequest<GroupPreview>(`/api/groups/${groupId}/preview`, {
        method: "POST",
      });
      setPreview(p);
    } catch (err: any) {
      setError(err?.message ?? "Could not preview group order");
    } finally {
      setBusyId(null);
    }
  };

  const handlePlaceGroup = async () => {
    if (!preview || placing) return;
    setPlacing(true);
    setError(null);
    try {
      const body: Record<string, string> = { confirmation_id: preview.confirmation_id };
      if (highValueChallenge) body.high_value_challenge_id = highValueChallenge;
      const res = await apiRequest<{
        order_id?: string;
        status?: string;
        high_value_challenge_id?: string;
      }>(`/api/groups/${groupId}/place`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (res.status === "HIGH_VALUE_CONFIRMATION_REQUIRED" && res.high_value_challenge_id) {
        setHighValueChallenge(res.high_value_challenge_id);
        setPlacing(false);
        return;
      }
      setPreview(null);
      if (res.order_id) {
        navigate(`/orders/${res.order_id}`);
      }
    } catch (err: any) {
      setError(err?.message ?? "Could not place group order");
    } finally {
      setPlacing(false);
    }
  };

  const pct =
    group && group.budget_inr > 0
      ? Math.min(100, Math.round((group.total_inr / group.budget_inr) * 100))
      : 0;

  return (
    <AppShell>
      <div className="p-5 lg:p-8 max-w-6xl mx-auto space-y-6">
        <div className="flex items-center justify-between gap-3">
          <Link to="/groups" className="text-sm text-[#78716C] hover:text-[#292524]">
            ← Back to Group orders
          </Link>
          {live && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 text-[#16A34A] px-2.5 py-0.5 text-[11px] font-semibold">
              ● Live
            </span>
          )}
        </div>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-[#DC2626]">
            {error}
          </div>
        )}

        {group && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Left/Center: Group Info + Restaurant Menu */}
            <div className="lg:col-span-2 space-y-5 min-w-0">
              <div className="rounded-2xl bg-white border border-[#E7E5E4] p-5 space-y-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h1 className="text-xl font-bold text-[#292524]">{group.name}</h1>
                    <p className="text-sm text-[#78716C]">{group.restaurant_name}</p>
                  </div>
                  <span className="rounded-full bg-orange-50 text-[#EA580C] px-3 py-1 text-xs font-semibold">
                    {group.status}
                  </span>
                </div>

                {group.final_order_id && (
                  <Link
                    to={`/orders/${group.final_order_id}`}
                    className="inline-flex items-center rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2 text-xs font-semibold text-[#16A34A] hover:bg-emerald-100"
                  >
                    Track group order →
                  </Link>
                )}

                <div className="space-y-2">
                  <h2 className="text-xs font-bold uppercase tracking-wider text-[#78716C] flex items-center gap-1.5">
                    <Users className="h-3.5 w-3.5" /> Members ({group.members.length})
                  </h2>
                  <div className="flex flex-wrap gap-2">
                    {group.members.map((m) => (
                      <div
                        key={m.user_id}
                        className="rounded-full bg-[#FAF9F7] border border-[#E7E5E4] px-3 py-1 text-xs"
                      >
                        <span className="font-semibold text-[#292524]">{m.name}</span>{" "}
                        <span className="text-[#78716C]">({m.role})</span> · ₹{m.subtotal_inr}
                      </div>
                    ))}
                  </div>
                </div>

                {isHost && group.status === "OPEN" && (
                  <div className="space-y-2">
                    <button
                      type="button"
                      onClick={() => void handleRegenerate()}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#E7E5E4] px-3.5 py-2 text-xs font-semibold text-[#292524] hover:border-[#F97316]"
                    >
                      <Copy className="h-3.5 w-3.5" /> Generate invite link
                    </button>
                    {inviteLink && (
                      <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3 text-xs font-mono break-all">
                        {inviteLink}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Restaurant Menu */}
              {group.status === "OPEN" && (
                <div className="space-y-3">
                  <h2 className="text-base font-bold text-[#292524]">
                    {group.restaurant_name} menu ({menu.length} eligible for you)
                  </h2>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {menu.map((d) => (
                      <div
                        key={d.id}
                        className="rounded-2xl bg-white border border-[#E7E5E4] p-4 flex items-center justify-between gap-3"
                      >
                        <div className="min-w-0">
                          <p className="text-sm font-bold text-[#292524] truncate">{d.name}</p>
                          <p className="text-xs text-[#78716C]">
                            <span className="font-semibold text-[#292524]">₹{d.price_inr}</span> ·{" "}
                            <span className="capitalize">{d.veg_type}</span> · Spice {d.spice_level}/5
                          </p>
                        </div>
                        <button
                          type="button"
                          disabled={busyId === d.id}
                          onClick={() => void handleAddDish(d.id)}
                          className="inline-flex items-center gap-1 rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white text-xs font-semibold px-3 py-2 shrink-0"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          {busyId === d.id ? "..." : "Add"}
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Right: Shared Group Cart & Host Checkout */}
            <div className="space-y-4">
              <div className="rounded-2xl bg-white border border-[#E7E5E4] p-5 space-y-4 sticky top-20">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-[#292524]">Shared group cart</h2>
                  <span className="text-xs text-[#78716C]">v{group.cart_version}</span>
                </div>

                <div className="rounded-xl bg-emerald-50 border border-emerald-100 p-3 space-y-1.5">
                  <div className="flex justify-between text-xs font-semibold text-[#16A34A]">
                    <span>Shared budget: ₹{group.budget_inr}</span>
                    <span>₹{group.remaining_budget_inr} left</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-emerald-100 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[#16A34A] transition-all"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>

                {group.items.length === 0 ? (
                  <p className="text-xs text-[#78716C] text-center py-4 border border-dashed border-[#E7E5E4] rounded-xl">
                    No items added yet. Select dishes from the menu.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {group.items.map((item) => {
                      const isMine = user?.id === item.user_id;
                      return (
                        <div key={item.id} className="pb-3 border-b border-[#E7E5E4] space-y-1.5">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <p className="text-sm font-semibold text-[#292524]">{item.dish_name}</p>
                              <p className="text-[11px] text-[#78716C]">Added by {item.user_name}</p>
                            </div>
                            <span className="text-sm font-semibold text-[#292524]">
                              ₹{item.line_total_inr}
                            </span>
                          </div>
                          {isMine && group.status === "OPEN" ? (
                            <div className="flex items-center justify-between">
                              <div className="inline-flex items-center rounded-lg border border-orange-200 bg-orange-50/60">
                                <button
                                  type="button"
                                  disabled={busyId === item.id}
                                  onClick={() =>
                                    item.quantity <= 1
                                      ? handleRemoveItem(item.id)
                                      : handleUpdateQty(item.id, item.quantity - 1)
                                  }
                                  className="px-2 py-1 text-[#EA580C]"
                                >
                                  <Minus className="h-3 w-3" />
                                </button>
                                <span className="px-2.5 text-xs font-semibold">{item.quantity}</span>
                                <button
                                  type="button"
                                  disabled={busyId === item.id}
                                  onClick={() => handleUpdateQty(item.id, item.quantity + 1)}
                                  className="px-2 py-1 text-[#EA580C]"
                                >
                                  <Plus className="h-3 w-3" />
                                </button>
                              </div>
                              <button
                                type="button"
                                onClick={() => void handleRemoveItem(item.id)}
                                className="text-[11px] text-[#78716C] hover:text-[#DC2626] flex items-center gap-1"
                              >
                                <Trash2 className="h-3 w-3" /> Remove
                              </button>
                            </div>
                          ) : (
                            <p className="text-[11px] text-[#78716C]">Qty: {item.quantity}</p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="flex justify-between text-base font-bold text-[#292524] pt-1">
                  <span>Group total</span>
                  <span>₹{group.total_inr}</span>
                </div>

                {group.status === "OPEN" &&
                  (isHost ? (
                    <button
                      type="button"
                      disabled={group.items.length === 0 || busyId === "preview"}
                      onClick={() => void handleReviewGroup()}
                      className="w-full rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white text-sm font-semibold py-3 transition"
                    >
                      {busyId === "preview" ? "Preparing preview..." : "Review Group Order"}
                    </button>
                  ) : (
                    <p className="text-xs text-center text-[#78716C] bg-[#FAF9F7] rounded-xl py-2.5 px-3">
                      Waiting for the host to place the order.
                    </p>
                  ))}

                <p className="text-[10px] text-center text-[#78716C]">
                  Contribution subtotals are informational. Simulated order only.
                </p>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Host Group Order Review Modal (Swiggy/Zomato-style) */}
      {preview && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4 overflow-y-auto">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 space-y-4 shadow-xl border border-[#E7E5E4] my-6">
            <h2 className="text-lg font-bold text-[#292524]">Review group order</h2>
            <p className="text-xs text-[#78716C]">
              {preview.group.name} · {preview.group.restaurant_name}
            </p>

            {/* Delivery Address */}
            <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#292524] flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5 text-[#F97316]" /> Delivery address
                </span>
                <Link
                  to="/profile"
                  onClick={() => setPreview(null)}
                  className="text-[11px] font-semibold text-[#EA580C] hover:underline"
                >
                  {addresses.length > 0 ? "Manage addresses" : "+ Add address"}
                </Link>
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
                  No saved address yet. Add one in Saved preferences (supports Locate me).
                </p>
              )}
              {selectedAddress && (
                <p className="text-[11px] text-[#78716C]">
                  Delivering to: {selectedAddress.address_line}, {selectedAddress.city}
                </p>
              )}
            </div>

            {/* Contact / Billing Info */}
            <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3.5 space-y-2.5">
              <p className="text-xs font-bold text-[#292524] flex items-center gap-1.5">
                <Phone className="h-3.5 w-3.5 text-[#F97316]" /> Receiver &amp; billing details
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

            {/* Items & Per-Member Split */}
            <div className="space-y-2 border-y border-[#E7E5E4] py-3">
              {preview.group.items.map((item) => (
                <div key={item.id} className="flex justify-between text-sm">
                  <span>
                    {item.quantity}x {item.dish_name}{" "}
                    <span className="text-xs text-[#78716C]">({item.user_name})</span>
                  </span>
                  <span className="font-semibold">₹{item.line_total_inr}</span>
                </div>
              ))}
            </div>

            {/* Bill Details */}
            <div className="space-y-1 text-xs text-[#78716C]">
              <div className="flex justify-between">
                <span>Item total</span>
                <span>₹{preview.group.total_inr}</span>
              </div>
              <div className="flex justify-between">
                <span>Delivery fee (simulated)</span>
                <span className="text-[#16A34A] font-medium">FREE</span>
              </div>
              <div className="flex justify-between text-base font-bold text-[#292524] pt-1.5 border-t border-[#E7E5E4]">
                <span>To pay</span>
                <span>₹{preview.group.total_inr}</span>
              </div>
            </div>

            {highValueChallenge && (
              <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 flex items-start gap-2 text-xs text-amber-900">
                <AlertTriangle className="h-4 w-4 text-[#D97706] shrink-0 mt-0.5" />
                <span>
                  This group order exceeds <strong>₹2,000</strong>. Click again to confirm.
                </span>
              </div>
            )}

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setPreview(null);
                  setHighValueChallenge(null);
                }}
                className="flex-1 rounded-xl border border-[#E7E5E4] py-2.5 text-sm font-medium"
              >
                Back
              </button>
              <button
                type="button"
                disabled={placing || (contactPhone.length > 0 && contactPhone.length !== 10)}
                onClick={() => void handlePlaceGroup()}
                className="flex-1 rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white py-2.5 text-sm font-semibold"
              >
                {placing
                  ? "Placing..."
                  : highValueChallenge
                  ? "Confirm high-value order"
                  : "Confirm group order"}
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}

export function GroupJoinPage() {
  const { inviteToken } = useParams<{ inviteToken: string }>();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!inviteToken) return;
    void apiRequest<GroupSummary>("/api/groups/join", {
      method: "POST",
      body: JSON.stringify({ invite_token: inviteToken }),
    })
      .then((g) => navigate(`/groups/${g.group_id}`))
      .catch((err: any) => setError(err?.message ?? "Could not join group"));
  }, [inviteToken, navigate]);

  return (
    <AppShell>
      <div className="p-8 max-w-md mx-auto text-center space-y-3">
        <p className="text-sm font-semibold text-[#292524]">
          {error ? error : "Joining group order..."}
        </p>
      </div>
    </AppShell>
  );
}
