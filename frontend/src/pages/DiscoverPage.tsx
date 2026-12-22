import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Clock, Star, Utensils } from "lucide-react";
import { apiRequest, Restaurant } from "../api";
import { AppShell } from "../components/AppShell";
import { CartPanel } from "../components/CartPanel";

export function DiscoverPage() {
  const [searchParams] = useSearchParams();
  const initialQ = searchParams.get("q") ?? "";
  const [query, setQuery] = useState(initialQ);
  const [maxPrice, setMaxPrice] = useState("");
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (q: string, price: string) => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ page_size: "20" });
      if (q.trim()) params.set("q", q.trim());
      if (price.trim()) params.set("max_price", price.trim());
      const res = await apiRequest<{ restaurants: Restaurant[] }>(
        `/api/restaurants/search?${params.toString()}`
      );
      setRestaurants(res.restaurants);
    } catch (err: any) {
      setError(err?.message ?? "Failed to load restaurants");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(query, maxPrice);
  }, []);

  return (
    <AppShell
      onSearch={(q) => {
        setQuery(q);
        void load(q, maxPrice);
      }}
      rightPanel={<CartPanel />}
    >
      <div className="p-5 lg:p-8 max-w-4xl mx-auto space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-[#292524]">Discover restaurants</h1>
            <p className="text-sm text-[#78716C]">
              Filtered automatically by your saved dietary &amp; allergen preferences.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="number"
              placeholder="Max ₹"
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              className="w-24 rounded-xl border border-[#E7E5E4] bg-white px-3 py-2 text-sm"
            />
            <button
              type="button"
              onClick={() => void load(query, maxPrice)}
              className="rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-sm font-semibold px-4 py-2 transition"
            >
              Filter
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-4 text-sm text-[#DC2626]">
            {error}
          </div>
        )}

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-36 rounded-2xl bg-white border border-[#E7E5E4] animate-pulse" />
            ))}
          </div>
        ) : restaurants.length === 0 ? (
          <div className="rounded-2xl bg-white border border-[#E7E5E4] p-10 text-center space-y-2">
            <p className="text-base font-semibold text-[#292524]">No matching restaurants found</p>
            <p className="text-sm text-[#78716C]">Try relaxing your price filter or search query.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {restaurants.map((r) => {
              const firstDish = r.dishes?.[0];
              return (
                <Link
                  key={r.id}
                  to={`/restaurants/${r.id}`}
                  className="group rounded-2xl bg-white border border-[#E7E5E4] hover:border-[#F97316] p-4 transition flex flex-col justify-between gap-3 shadow-sm"
                >
                  <div className="flex items-start gap-3">
                    <div className="h-14 w-14 rounded-xl bg-orange-50 border border-orange-100 flex items-center justify-center shrink-0">
                      <Utensils className="h-6 w-6 text-[#F97316]" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <h2 className="text-base font-bold text-[#292524] group-hover:text-[#EA580C] truncate">
                        {r.name}
                      </h2>
                      <p className="text-xs text-[#78716C]">{r.cuisine}</p>
                      <div className="flex items-center gap-3 mt-1.5 text-xs text-[#78716C]">
                        <span className="inline-flex items-center gap-1 font-medium text-[#292524]">
                          <Star className="h-3.5 w-3.5 text-[#D97706] fill-[#D97706]" />
                          {r.rating}
                        </span>
                        {firstDish && (
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3.5 w-3.5" />
                            {firstDish.delivery_eta_minutes} min
                          </span>
                        )}
                        <span className="text-[#16A34A] font-medium">
                          {r.matching_dish_count ?? r.dishes?.length ?? 0} eligible
                        </span>
                      </div>
                    </div>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
