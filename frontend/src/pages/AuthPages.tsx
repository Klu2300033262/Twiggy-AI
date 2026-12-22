import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { apiRequest, COMMON_ALLERGENS, SUPPORTED_CITIES } from "../api";
import { useAuth } from "../AuthContext";
import { TwiggyLogo } from "../components/AppShell";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate("/genie");
    } catch (err: any) {
      setError(err?.message ?? "Login failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF9F7] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white rounded-2xl border border-[#E7E5E4] shadow-sm p-8 space-y-6">
        <div className="flex flex-col items-center text-center gap-2">
          <TwiggyLogo />
          <h1 className="text-xl font-bold text-[#292524] mt-2">Welcome back</h1>
          <p className="text-sm text-[#78716C]">Sign in to order with Genie AI</p>
        </div>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-sm text-[#DC2626]">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[#292524] mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#F97316]/30 focus:border-[#F97316]"
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#292524] mb-1">Password</label>
            <div className="relative">
              <input
                type={showPw ? "text" : "password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3.5 py-2.5 pr-10 text-sm focus:outline-none focus:ring-2 focus:ring-[#F97316]/30 focus:border-[#F97316]"
                placeholder="••••••••"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-[#78716C]"
                aria-label="Toggle password visibility"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white font-semibold text-sm py-3 transition"
          >
            {busy ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p className="text-center text-sm text-[#78716C]">
          New to Twiggy?{" "}
          <Link to="/signup" className="font-semibold text-[#EA580C] hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}

export function SignupPage() {
  const { signup } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signup(name, email, password);
      navigate("/onboarding");
    } catch (err: any) {
      setError(err?.message ?? "Signup failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF9F7] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white rounded-2xl border border-[#E7E5E4] shadow-sm p-8 space-y-6">
        <div className="flex flex-col items-center text-center gap-2">
          <TwiggyLogo />
          <h1 className="text-xl font-bold text-[#292524] mt-2">Create your account</h1>
          <p className="text-sm text-[#78716C]">Personalize your diet, allergens &amp; budget</p>
        </div>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-sm text-[#DC2626]">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[#292524] mb-1">Full name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#F97316]/30 focus:border-[#F97316]"
              placeholder="Aarav Sharma"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#292524] mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#F97316]/30 focus:border-[#F97316]"
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#292524] mb-1">Password (min 8 chars)</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-[#E7E5E4] bg-[#FAF9F7] px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#F97316]/30 focus:border-[#F97316]"
              placeholder="••••••••"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 text-white font-semibold text-sm py-3 transition"
          >
            {busy ? "Creating account..." : "Continue to preferences"}
          </button>
        </form>

        <p className="text-center text-sm text-[#78716C]">
          Already have an account?{" "}
          <Link to="/login" className="font-semibold text-[#EA580C] hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}

export function OnboardingPage() {
  const { profile, refreshProfile } = useAuth();
  const navigate = useNavigate();
  const [city, setCity] = useState(profile?.city ?? "Hyderabad");
  const [diet, setDiet] = useState<"veg" | "jain" | "eggetarian" | "nonveg">(profile?.diet ?? "veg");
  const [allergens, setAllergens] = useState<string[]>(profile?.allergens ?? []);
  const [budget, setBudget] = useState(profile?.default_budget ? String(profile.default_budget) : "500");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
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
      navigate("/genie");
    } catch (err: any) {
      setError(err?.message ?? "Could not save preferences");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF9F7] flex items-center justify-center p-4">
      <div className="w-full max-w-lg bg-white rounded-2xl border border-[#E7E5E4] shadow-sm p-8 space-y-6">
        <div className="text-center space-y-1">
          <h1 className="text-xl font-bold text-[#292524]">Set your food preferences</h1>
          <p className="text-sm text-[#78716C]">
            Twiggy enforces your dietary and allergen rules in backend code.
          </p>
        </div>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-sm text-[#DC2626]">
            {error}
          </div>
        )}

        <form onSubmit={handleSave} className="space-y-5">
          <div>
            <label className="block text-xs font-semibold text-[#292524] mb-1.5">City</label>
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
                  className={`rounded-xl border px-3 py-2 text-xs font-semibold capitalize transition ${
                    diet === d
                      ? "bg-orange-50 border-[#F97316] text-[#EA580C]"
                      : "bg-white border-[#E7E5E4] text-[#292524]"
                  }`}
                >
                  {d}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#292524] mb-1.5">Allergens to exclude</label>
            <div className="flex flex-wrap gap-2">
              {COMMON_ALLERGENS.map((a) => (
                <button
                  type="button"
                  key={a}
                  onClick={() => toggleAllergen(a)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium capitalize transition ${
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
            <label className="block text-xs font-semibold text-[#292524] mb-1.5">
              Default ordering budget (₹ INR)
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
            disabled={busy}
            className="w-full rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white font-semibold text-sm py-3 transition"
          >
            {busy ? "Saving..." : "Save & Meet Genie"}
          </button>
        </form>
      </div>
    </div>
  );
}
