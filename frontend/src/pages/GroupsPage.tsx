import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Copy, Users } from "lucide-react";
import { apiRequest, Restaurant } from "../api";
import { AppShell } from "../components/AppShell";

interface GroupSummary {
  group_id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  budget_inr: number;
  total_inr: number;
  remaining_budget_inr: number;
  invite_token?: string;
  members: Array<{ user_id: string; name: string; role: string; subtotal_inr: number }>;
  items: Array<{ id: string; user_name: string; dish_name: string; quantity: number; line_total_inr: number }>;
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
      <div className="p-5 lg:p-8 max-w-3xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-[#292524]">Group orders</h1>
          <p className="text-sm text-[#78716C]">
            Order together from one restaurant with a shared budget and individual diet guardrails.
          </p>
        </div>

        {error && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-[#DC2626]">{error}</div>}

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
              <div className="flex items-center justify-between">
                <div>
                  <p className="font-bold text-[#292524]">{g.name}</p>
                  <p className="text-xs text-[#78716C]">{g.restaurant_name} · {g.members.length} members</p>
                </div>
                <div className="text-right">
                  <p className="font-bold text-[#292524]">₹{g.total_inr} / ₹{g.budget_inr}</p>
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
  const [group, setGroup] = useState<GroupSummary | null>(null);
  const [inviteLink, setInviteLink] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void apiRequest<GroupSummary>(`/api/groups/${groupId}`)
      .then(setGroup)
      .catch((err: any) => setError(err?.message ?? "Could not load group"));
  }, [groupId]);

  const handleRegenerate = async () => {
    const res = await apiRequest<{ invite_token: string }>(`/api/groups/${groupId}/invite`, { method: "POST" });
    setInviteLink(`${window.location.origin}/group/join/${res.invite_token}`);
  };

  return (
    <AppShell>
      <div className="p-5 lg:p-8 max-w-3xl mx-auto space-y-5">
        <Link to="/groups" className="text-sm text-[#78716C] hover:text-[#292524]">← Back to Group orders</Link>
        {error && <div className="rounded-xl bg-red-50 p-3 text-xs text-[#DC2626]">{error}</div>}
        {group && (
          <div className="rounded-2xl bg-white border border-[#E7E5E4] p-6 space-y-5">
            <div className="flex items-start justify-between">
              <div>
                <h1 className="text-xl font-bold text-[#292524]">{group.name}</h1>
                <p className="text-sm text-[#78716C]">{group.restaurant_name}</p>
              </div>
              <span className="rounded-full bg-orange-50 text-[#EA580C] px-3 py-1 text-xs font-semibold">{group.status}</span>
            </div>

            <div className="rounded-xl bg-emerald-50 border border-emerald-100 p-3 text-xs text-[#16A34A] font-semibold">
              Shared budget: ₹{group.budget_inr} · Total: ₹{group.total_inr} · Remaining: ₹{group.remaining_budget_inr}
            </div>

            <div className="space-y-2">
              <h2 className="text-sm font-bold text-[#292524] flex items-center gap-1.5">
                <Users className="h-4 w-4" /> Members ({group.members.length})
              </h2>
              {group.members.map((m) => (
                <div key={m.user_id} className="flex justify-between text-xs bg-[#FAF9F7] rounded-lg px-3 py-2">
                  <span>{m.name} ({m.role})</span>
                  <span className="font-semibold">₹{m.subtotal_inr}</span>
                </div>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleRegenerate()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E7E5E4] px-3.5 py-2 text-xs font-semibold text-[#292524] hover:border-[#F97316]"
              >
                <Copy className="h-3.5 w-3.5" /> Generate invite link
              </button>
            </div>
            {inviteLink && (
              <div className="rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] p-3 text-xs font-mono break-all">
                {inviteLink}
              </div>
            )}
          </div>
        )}
      </div>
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
