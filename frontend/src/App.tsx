import { useEffect, useState } from "react";

interface HealthResponse {
  status: string;
  service: string;
  environment: string;
  version: string;
  database: string;
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const checkHealth = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/health`);
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const data: HealthResponse = await res.json();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : "Failed to reach backend");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void checkHealth();
  }, []);

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 p-8 shadow-xl">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Twiggy Genie</h1>
            <p className="text-sm text-slate-400">Stage 1: Project Setup &amp; Backend Connectivity</p>
          </div>
          <span
            className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${
              loading
                ? "bg-amber-500/15 text-amber-300"
                : health
                ? "bg-emerald-500/15 text-emerald-300"
                : "bg-rose-500/15 text-rose-300"
            }`}
          >
            {loading ? "Checking..." : health ? "Connected" : "Offline"}
          </span>
        </div>

        <div className="rounded-xl bg-slate-950/60 border border-slate-800 p-4 space-y-2 text-sm">
          <div className="flex justify-between">
            <span className="text-slate-400">API Base URL</span>
            <span className="font-mono text-slate-200">{API_BASE_URL}</span>
          </div>
          {health && (
            <>
              <div className="flex justify-between">
                <span className="text-slate-400">Service</span>
                <span className="text-slate-200">{health.service}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Version</span>
                <span className="font-mono text-slate-200">{health.version}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Environment</span>
                <span className="text-slate-200">{health.environment}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Database</span>
                <span
                  className={
                    health.database === "connected"
                      ? "text-emerald-300 font-medium"
                      : "text-amber-300 font-medium"
                  }
                >
                  {health.database}
                </span>
              </div>
            </>
          )}
          {error && (
            <div className="pt-2 text-rose-300">
              Connection error: <span className="font-mono">{error}</span>
            </div>
          )}
        </div>

        <button
          onClick={() => void checkHealth()}
          className="mt-6 w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-500 transition"
        >
          Re-check Backend Health
        </button>
      </div>
    </main>
  );
}
