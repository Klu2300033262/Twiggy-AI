import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./AuthContext";
import { AppShell } from "./components/AppShell";
import { CartPanel } from "./components/CartPanel";
import { LoginPage, OnboardingPage, SignupPage } from "./pages/AuthPages";
import { DiscoverPage } from "./pages/DiscoverPage";
import { GeniePage } from "./pages/GeniePage";
import { GroupDetailPage, GroupJoinPage, GroupsPage } from "./pages/GroupsPage";
import { OrderDetailPage, OrdersPage } from "./pages/OrdersPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RestaurantPage } from "./pages/RestaurantPage";

function Protected({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen bg-[#FAF9F7] flex items-center justify-center text-sm text-[#78716C]">
        Loading Twiggy Genie...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function MobileCartPage() {
  return (
    <AppShell>
      <div className="p-5 max-w-md mx-auto">
        <CartPanel />
      </div>
    </AppShell>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/signup" element={<SignupPage />} />
          <Route
            path="/onboarding"
            element={
              <Protected>
                <OnboardingPage />
              </Protected>
            }
          />
          <Route
            path="/discover"
            element={
              <Protected>
                <DiscoverPage />
              </Protected>
            }
          />
          <Route
            path="/restaurants/:restaurantId"
            element={
              <Protected>
                <RestaurantPage />
              </Protected>
            }
          />
          <Route
            path="/genie"
            element={
              <Protected>
                <GeniePage />
              </Protected>
            }
          />
          <Route
            path="/genie/:conversationId"
            element={
              <Protected>
                <GeniePage />
              </Protected>
            }
          />
          <Route
            path="/cart"
            element={
              <Protected>
                <MobileCartPage />
              </Protected>
            }
          />
          <Route
            path="/orders"
            element={
              <Protected>
                <OrdersPage />
              </Protected>
            }
          />
          <Route
            path="/orders/:orderId"
            element={
              <Protected>
                <OrderDetailPage />
              </Protected>
            }
          />
          <Route
            path="/groups"
            element={
              <Protected>
                <GroupsPage />
              </Protected>
            }
          />
          <Route
            path="/groups/:groupId"
            element={
              <Protected>
                <GroupDetailPage />
              </Protected>
            }
          />
          <Route
            path="/group/join/:inviteToken"
            element={
              <Protected>
                <GroupJoinPage />
              </Protected>
            }
          />
          <Route
            path="/profile"
            element={
              <Protected>
                <ProfilePage />
              </Protected>
            }
          />
          <Route
            path="/settings"
            element={
              <Protected>
                <ProfilePage />
              </Protected>
            }
          />
          <Route path="*" element={<Navigate to="/genie" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
