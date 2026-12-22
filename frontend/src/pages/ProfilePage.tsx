import React, { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { apiRequest, COMMON_ALLERGENS, SUPPORTED_CITIES } from "../api";
import { useAuth } from "../AuthContext";
import { AppShell } from "../components/AppShell";

interface MemoryItem {
  id: string;
  pref_type: string;
  pref_value: string;
  source: string;
  frequency: number;
  updated_at: string;
}

export function ProfilePage() {
  const { profile, refreshProfile } = useAuth();
  const [city, setCity] = useState(profile?.city ?? "Hyderabad");
  const [diet, setDiet] = useState<"veg" | "jain" | "eggetarian" | "nonveg">(profile?.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(profile?.allergens ?? []);
  const [budget, setBudget] = useState(profile?.default_budget ? String(profile.default_budget) : "");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [memoryEnabled, setMemoryEnabled] = useState(true);
  const [memories, setMemories] = useState<MemoryItem[]>([]);

  const loadMemories = async () => {
    try {
      const res = await apiRequest<{ memory_enabled: boolean; preferences: MemoryItem[] }>(
        "/api/preferences"
      );
      setMemoryEnabled(res.memory_enabled);
      setMemories(res.preferences);
    } catch {
      // ignore initial load error
    }
  };

  useEffect(() => {
    void loadMemories();
  }, []);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    setError(null);
    try {
      await apiRequest("/api/profile", {
        method: "PATCH",
        body: JSON.stringify({
          city,
          diet,
          allergens,
          default_budget: budget ? Number(budget) : undefined,
        }),
      });
      await refreshProfile();
      setSaved(true);
    } catch (err: any) {
      setError(err?.message ?? "Failed to update profile");
    }
  };

  const handleToggleMemory = async () => {
    const next = !memoryEnabled;
    await apiRequest("/api/preferences/settings", {
      method: "PATCH",
      body: JSON.stringify({ memory_enabled: next }),
    });
    setMemoryEnabled(next);
  };

  const handleDeleteMemory = async (id: string) => {
    await apiRequest(`/api/preferences/${id}`, { method: "DELETE" });
    setMemories((prev) => prev.filter((m) => m.id !== id));
  };

  const handleClearMemories = async () => {
    await apiRequest("/api/preferences", { method: "DELETE" });
    setMemories([]);
  };

  return (
    <AppShell>
      <div className="p-5 lg:p-8 max-w-2xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold text-[#292524]">Saved preferences</h1>
        <form onSubmit={handleSave} className="rounded-2xl bg-white border border-[#E7E5E4] p-6 space-y-5">
          {error && <div className="rounded-lg bg-red-50 text-[#DC2626] p-3 text-xs">{error}</div>}
          {saved && (
            <div className="rounded-lg bg-emerald-50 text-[#16A34A] p-3 text-xs">
              Preferences saved successfully.
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-[#292524] mb-1">City</label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3.5 py-2.5 text-sm"
            >
              {SUPPORTED_CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#292524] mb-1.5">Dietary preference</label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {(["veg", "jain", "eggetarian", "nonveg"] as const).map((d) => (
                <button
                  type="button"
                  key={d}
                  onClick={() => setDiet(d)}
                  className={`rounded-xl border px-3 py-2 text-xs font-semibold capitalize ${
                    diet === d ? "bg-orange-50 border-[#F97316] text-[#EA580C]" : "border-[#E7E5E4]"
                  }`}
                >
                  {d}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#292524] mb-1.5">Allergens</label>
            <div className="flex flex-wrap gap-2">
              {COMMON_ALLERGENS.map((a) => (
                <button
                  type="button"
                  key={a}
                  onClick={() => toggleAllergen(a)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium capitalize ${
                    allergens.includes(a)
                      ? "bg-orange-50 border-[#F97316] text-[#EA580C]"
                      : "bg-[#FAF9F7] border-[#E7E5E4] text-[#78716C]"
                  }`}
                >
                  {a.replace("_", " ")}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#292524] mb-1">
              Default budget (₹ INR)
            </label>
            <input
              type="number"
              min={50}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className="w-full rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3.5 py-2.5 text-sm"
            />
          </div>

          <button
            type="submit"
            className="rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-sm font-semibold px-6 py-2.5 transition"
          >
            Save preferences
          </button>
        </form>

        {/* Genie Remembers (Stage 9 Preference Memory) */}
        <div className="rounded-2xl bg-white border border-[#E7E5E4] p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-[#292524]">Genie remembers</h2>
              <p className="text-xs text-[#78716C]">
                Order-based preferences never override your dietary or allergen rules.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void handleToggleMemory()}
              className={`rounded-full px-3 py-1 text-xs font-semibold border transition ${
                memoryEnabled
                  ? "bg-emerald-50 border-emerald-200 text-[#16A34A]"
                  : "bg-[#FAF9F7] border-[#E7E5E4] text-[#78716C]"
              }`}
            >
              {memoryEnabled ? "Memory On" : "Memory Off"}
            </button>
          </div>

          {memories.length === 0 ? (
            <p className="text-xs text-[#78716C]">No remembered preferences yet.</p>
          ) : (
            <div className="space-y-2">
              {memories.map((m) => (
                <div
                  key={m.id}
                  className="flex items-center justify-between rounded-xl bg-[#FAF9F7] border border-[#E7E5E4] px-3.5 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-[#292524]">{m.pref_value}</span>
                    <span className="text-[#78716C] ml-2 capitalize">
                      {m.pref_type} · {m.source}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleDeleteMemory(m.id)}
                    className="text-[#78716C] hover:text-[#DC2626]"
                    aria-label="Remove preference"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
              <button
                type="button"
                onClick={() => void handleClearMemories()}
                className="text-xs font-medium text-[#DC2626] hover:underline pt-1"
              >
                Clear remembered preferences
              </button>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
