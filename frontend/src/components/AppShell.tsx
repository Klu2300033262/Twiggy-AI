import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Compass,
  LogOut,
  MapPin,
  Menu,
  MessageSquarePlus,
  Search,
  Settings,
  ShoppingBag,
  Sparkles,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useAuth } from "../AuthContext";

interface AppShellProps {
  children: React.ReactNode;
  rightPanel?: React.ReactNode;
  onSearch?: (query: string) => void;
}

export function TwiggyLogo() {
  return (
    <Link to="/genie" className="flex items-center gap-2 shrink-0">
      <div className="h-8 w-8 rounded-lg bg-[#F97316] flex items-center justify-center shadow-sm">
        <span className="text-white font-black text-base leading-none">V</span>
      </div>
      <span className="text-xl font-extrabold tracking-tight text-[#EA580C]">twiggy</span>
    </Link>
  );
}

export function AppShell({ children, rightPanel, onSearch }: AppShellProps) {
  const { user, profile, cart, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [searchValue, setSearchValue] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const navItems = [
    { to: "/discover", label: "Discover", icon: Compass },
    { to: "/genie", label: "Genie AI", icon: Sparkles },
    { to: "/orders", label: "My orders", icon: ShoppingBag },
    { to: "/profile", label: "Saved preferences", icon: SlidersHorizontal },
    { to: "/settings", label: "Settings", icon: Settings },
  ];

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (onSearch) {
      onSearch(searchValue);
    } else {
      navigate(`/discover?q=${encodeURIComponent(searchValue.trim())}`);
    }
  };

  const dietLabel =
    profile?.diet === "veg"
      ? "Veg"
      : profile?.diet === "jain"
      ? "Jain"
      : profile?.diet === "eggetarian"
      ? "Eggetarian"
      : "Non-veg";

  const allergensText =
    profile?.allergens && profile.allergens.length > 0
      ? `No ${profile.allergens.join(", ")}`
      : "No allergens";

  const initial = (user?.name || user?.email || "U").charAt(0).toUpperCase();

  return (
    <div className="min-h-screen bg-[#FAF9F7] flex flex-col">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 h-16 bg-white border-b border-[#E7E5E4] px-4 lg:px-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            className="lg:hidden p-2 rounded-lg text-[#78716C] hover:bg-[#FAF9F7]"
            aria-label="Toggle navigation"
          >
            {sidebarOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <TwiggyLogo />
          <div className="hidden sm:flex items-center gap-1.5 text-sm text-[#78716C] pl-2">
            <MapPin className="h-4 w-4 text-[#78716C]" />
            <span className="font-medium text-[#292524]">{profile?.city ?? "Hyderabad"}</span>
          </div>
        </div>

        <form onSubmit={handleSearchSubmit} className="hidden md:flex flex-1 max-w-md mx-4">
          <div className="relative w-full">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#78716C]" />
            <input
              type="text"
              value={searchValue}
              onChange={(e) => setSearchValue(e.target.value)}
              placeholder="Search for dishes or restaurants"
              className="w-full rounded-full bg-[#FAF9F7] border border-[#E7E5E4] pl-9 pr-4 py-2 text-sm text-[#292524] placeholder:text-[#78716C] focus:outline-none focus:ring-2 focus:ring-[#F97316]/30 focus:border-[#F97316]"
            />
          </div>
        </form>

        <div className="flex items-center gap-3">
          <Link
            to="/cart"
            className="lg:hidden relative p-2 rounded-full bg-[#FAF9F7] border border-[#E7E5E4] text-[#292524]"
            aria-label="View cart"
          >
            <ShoppingBag className="h-4 w-4" />
            {(cart?.total_quantity ?? 0) > 0 && (
              <span className="absolute -top-1 -right-1 h-4 w-4 rounded-full bg-[#F97316] text-white text-[10px] font-bold flex items-center justify-center">
                {cart?.total_quantity}
              </span>
            )}
          </Link>
          <button
            type="button"
            onClick={() => navigate("/profile")}
            className="h-9 w-9 rounded-full bg-orange-100 text-[#EA580C] font-semibold text-sm flex items-center justify-center border border-orange-200 hover:bg-orange-200 transition"
            title={user?.email ?? "Profile"}
          >
            {initial}
          </button>
        </div>
      </header>

      {/* Body Grid */}
      <div className="flex-1 flex relative max-w-[1600px] w-full mx-auto">
        {/* Left Sidebar */}
        <aside
          className={`${
            sidebarOpen ? "fixed inset-y-16 left-0 z-20 flex" : "hidden lg:flex"
          } w-60 shrink-0 flex-col justify-between bg-[#FAF9F7] lg:bg-white border-r border-[#E7E5E4] p-4`}
        >
          <div className="space-y-6">
            <div>
              <p className="px-3 mb-2 text-[11px] font-semibold uppercase tracking-wider text-[#78716C]">
                Workspace
              </p>
              <nav className="space-y-1">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const active =
                    location.pathname === item.to ||
                    (item.to === "/genie" && location.pathname.startsWith("/genie/"));
                  return (
                    <Link
                      key={item.to}
                      to={item.to}
                      onClick={() => setSidebarOpen(false)}
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition ${
                        active
                          ? "bg-orange-50 text-[#EA580C]"
                          : "text-[#292524] hover:bg-[#FAF9F7]"
                      }`}
                    >
                      <Icon className={`h-4 w-4 ${active ? "text-[#F97316]" : "text-[#78716C]"}`} />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="px-1">
              <button
                type="button"
                onClick={() => {
                  setSidebarOpen(false);
                  navigate("/genie?new=1");
                }}
                className="w-full flex items-center justify-center gap-2 rounded-xl border border-[#E7E5E4] bg-white px-3 py-2 text-xs font-medium text-[#292524] hover:border-[#F97316] hover:text-[#EA580C] transition"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" />
                New Genie Chat
              </button>
            </div>
          </div>

          <div className="space-y-3 pt-4">
            <div className="rounded-xl bg-orange-50/80 border border-orange-100 p-3">
              <p className="text-xs font-semibold text-[#EA580C]">Your preferences</p>
              <p className="text-xs text-[#78716C] mt-0.5">
                {dietLabel} · {allergensText}
              </p>
              {profile?.default_budget && (
                <p className="text-[11px] text-[#78716C] mt-0.5">
                  Default budget: ₹{profile.default_budget}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => {
                logout();
                navigate("/login");
              }}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-[#78716C] hover:text-[#DC2626] hover:bg-red-50 transition"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
        </aside>

        {/* Center Main Content */}
        <main className="flex-1 min-w-0 bg-white lg:bg-[#FAF9F7]">{children}</main>

        {/* Optional Right Panel */}
        {rightPanel && (
          <aside className="hidden xl:flex w-80 shrink-0 flex-col bg-white border-l border-[#E7E5E4] p-5 sticky top-16 h-[calc(100vh-4rem)] overflow-y-auto">
            {rightPanel}
          </aside>
        )}
      </div>
    </div>
  );
}
