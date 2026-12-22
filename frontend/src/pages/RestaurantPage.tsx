import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Plus, Star } from "lucide-react";
import { apiRequest, Cart, Dish, Restaurant } from "../api";
import { useAuth } from "../AuthContext";
import { AppShell } from "../components/AppShell";
import { CartPanel } from "../components/CartPanel";

export function RestaurantPage() {
  const { restaurantId } = useParams<{ restaurantId: string }>();
  const { setCart } = useAuth();
  const [restaurant, setRestaurant] = useState<Restaurant | null>(null);
  const [eligible, setEligible] = useState<Dish[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [addingId, setAddingId] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiRequest<{
          restaurant: Restaurant;
          eligible_dishes: Dish[];
        }>(`/api/restaurants/${restaurantId}/menu`);
        setRestaurant(res.restaurant);
        setEligible(res.eligible_dishes);
      } catch (err: any) {
        setError(err?.message ?? "Could not load menu");
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [restaurantId]);

  const handleAdd = async (dishId: string) => {
    setAddingId(dishId);
    setError(null);
    try {
      const updated = await apiRequest<Cart>("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      });
      setCart(updated);
    } catch (err: any) {
      setError(err?.message ?? "Could not add dish to cart");
    } finally {
      setAddingId(null);
    }
  };

  return (
    <AppShell rightPanel={<CartPanel />}>
      <div className="p-5 lg:p-8 max-w-3xl mx-auto space-y-6">
        <Link to="/discover" className="inline-flex items-center gap-1.5 text-sm text-[#78716C] hover:text-[#292524]">
          <ArrowLeft className="h-4 w-4" /> Back to Discover
        </Link>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-3.5 text-sm text-[#DC2626]">
            {error}
          </div>
        )}

        {loading || !restaurant ? (
          <div className="h-40 rounded-2xl bg-white border border-[#E7E5E4] animate-pulse" />
        ) : (
          <>
            <div className="rounded-2xl bg-white border border-[#E7E5E4] p-6 space-y-2">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-bold text-[#292524]">{restaurant.name}</h1>
                  <p className="text-sm text-[#78716C]">
                    {restaurant.cuisine} · {restaurant.city}
                  </p>
                </div>
                <span
                  className={`rounded-full px-3 py-1 text-xs font-semibold ${
                    restaurant.is_open
                      ? "bg-emerald-50 text-[#16A34A]"
                      : "bg-red-50 text-[#DC2626]"
                  }`}
                >
                  {restaurant.is_open ? "Open" : "Closed"}
                </span>
              </div>
              <div className="flex items-center gap-3 text-xs text-[#78716C]">
                <span className="inline-flex items-center gap-1 font-medium text-[#292524]">
                  <Star className="h-3.5 w-3.5 text-[#D97706] fill-[#D97706]" />
                  {restaurant.rating}
                </span>
                <span>Hours: {restaurant.open_hours}</span>
              </div>
            </div>

            <div className="space-y-3">
              <h2 className="text-base font-bold text-[#292524]">
                Eligible menu items ({eligible.length})
              </h2>
              {eligible.map((d) => (
                <div
                  key={d.id}
                  className="rounded-2xl bg-white border border-[#E7E5E4] p-4 flex items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <h3 className="text-sm font-bold text-[#292524]">{d.name}</h3>
                    <p className="text-xs text-[#78716C]">
                      <span className="font-semibold text-[#292524]">₹{d.price_inr}</span> ·{" "}
                      <span className="capitalize">{d.veg_type}</span> · Spice {d.spice_level}/5 ·{" "}
                      {d.delivery_eta_minutes} min
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={!restaurant.is_open || addingId === d.id}
                    onClick={() => handleAdd(d.id)}
                    className="inline-flex items-center gap-1 rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white text-xs font-semibold px-3.5 py-2 transition shrink-0"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {addingId === d.id ? "Adding..." : "Add"}
                  </button>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
