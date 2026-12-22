import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, Cart, getStoredToken, Profile, setStoredToken, User } from "./api";

interface AuthContextValue {
  user: User | null;
  profile: Profile | null;
  cart: Cart | null;
  activeBudgetInr: number | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (name: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  refreshProfile: () => Promise<void>;
  refreshCart: () => Promise<void>;
  setCart: (cart: Cart | null) => void;
  setActiveBudgetInr: (val: number | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [activeBudgetInr, setActiveBudgetInr] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshProfile = useCallback(async () => {
    try {
      const p = await apiRequest<Profile>("/api/profile");
      setProfile(p);
    } catch {
      setProfile(null);
    }
  }, []);

  const refreshCart = useCallback(async () => {
    try {
      const c = await apiRequest<Cart>("/api/cart");
      setCart(c);
    } catch {
      setCart(null);
    }
  }, []);

  const loadSession = useCallback(async () => {
    if (!getStoredToken()) {
      setUser(null);
      setProfile(null);
      setCart(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest<User>("/api/auth/me");
      setUser(me);
      await Promise.all([refreshProfile(), refreshCart()]);
    } catch {
      setStoredToken(null);
      setUser(null);
      setProfile(null);
      setCart(null);
    } finally {
      setLoading(false);
    }
  }, [refreshCart, refreshProfile]);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  const login = async (email: string, password: string) => {
    const res = await apiRequest<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setStoredToken(res.access_token);
    setUser(res.user);
    await Promise.all([refreshProfile(), refreshCart()]);
  };

  const signup = async (name: string, email: string, password: string) => {
    const res = await apiRequest<{ access_token: string; user: User }>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    });
    setStoredToken(res.access_token);
    setUser(res.user);
    await Promise.all([refreshProfile(), refreshCart()]);
  };

  const logout = () => {
    setStoredToken(null);
    setUser(null);
    setProfile(null);
    setCart(null);
    setActiveBudgetInr(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        profile,
        cart,
        activeBudgetInr,
        loading,
        login,
        signup,
        logout,
        refreshProfile,
        refreshCart,
        setCart,
        setActiveBudgetInr,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
