import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Mic, MicOff, Plus, Send, Sparkles, Square, Utensils, Volume2, VolumeX } from "lucide-react";
import {
  apiRequest,
  ChatConversation,
  OrderPreview,
  Recommendation,
  streamSSE,
  ToolTrace,
} from "../api";
import { useAuth } from "../AuthContext";
import { AppShell } from "../components/AppShell";
import { CartPanel } from "../components/CartPanel";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition";
import { useTextToSpeech } from "../hooks/useTextToSpeech";

interface UIMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_trace?: ToolTrace[];
  recommendations?: Recommendation[];
}

const SUGGESTIONS = [
  "Find vegetarian food under ₹300 without peanuts.",
  "Show cheaper food",
  "Find spicy dishes",
  "What's in my cart?",
];

export function GeniePage() {
  const { setCart, refreshCart, setActiveBudgetInr } = useAuth();
  const navigate = useNavigate();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [language, setLanguage] = useState<"en-IN" | "hi-IN">("en-IN");
  const abortRef = useRef<AbortController | null>(null);
  const speech = useSpeechRecognition(language);
  const tts = useTextToSpeech(language);

  const ensureConversation = async (): Promise<string> => {
    if (conversationId) return conversationId;
    const conv = await apiRequest<ChatConversation>("/api/chat/conversations", { method: "POST" });
    setConversationId(conv.conversation_id);
    return conv.conversation_id;
  };

  useEffect(() => {
    void ensureConversation();
    return () => abortRef.current?.abort();
  }, []);

  const stopGenerating = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setSending(false);
  };

  const sendMessage = async (text: string) => {
    const cleaned = text.trim();
    if (!cleaned || sending) return;
    setSending(true);
    setError(null);

    const budgetMatch = cleaned.match(/(?:under|below|within|budget)\s*(?:rs\.?|inr|₹)?\s*(\d+)/i);
    if (budgetMatch) {
      setActiveBudgetInr(Number(budgetMatch[1]));
    }

    const tempUserId = `u-${Date.now()}`;
    const tempAsstId = `a-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: tempUserId, role: "user", content: cleaned },
      { id: tempAsstId, role: "assistant", content: "", tool_trace: [], recommendations: [] },
    ]);
    setInput("");

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const cid = await ensureConversation();
      await streamSSE(`/api/chat/conversations/${cid}/stream`, {
        method: "POST",
        body: JSON.stringify({ message: cleaned }),
        signal: controller.signal,
        onEvent: ({ event, data }) => {
          if (event === "tool_end") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId
                  ? { ...m, tool_trace: [...(m.tool_trace ?? []), data as ToolTrace] }
                  : m
              )
            );
          } else if (event === "recommendations") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId
                  ? { ...m, recommendations: data.recommendations ?? [] }
                  : m
              )
            );
          } else if (event === "cart_update" && data.cart) {
            setCart(data.cart);
          } else if (event === "text_delta") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId
                  ? { ...m, content: `${m.content}${data.delta ?? ""}` }
                  : m
              )
            );
          } else if (event === "order_placed" && data.order_id) {
            void refreshCart();
            navigate(`/orders/${data.order_id}`);
          } else if (event === "error") {
            setError(data.message ?? "Streaming error");
          }
        },
      });
      await refreshCart();
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        setError(err?.message ?? "Failed to stream message");
      }
    } finally {
      setSending(false);
      abortRef.current = null;
    }
  };

  const handleConfirmPreview = async () => {
    if (!preview || placing) return;
    setPlacing(true);
    setError(null);
    try {
      const order = await apiRequest<{ order_id: string }>("/api/orders/place", {
        method: "POST",
        body: JSON.stringify({ confirmation_id: preview.confirmation_id }),
      });
      setPreview(null);
      await refreshCart();
      navigate(`/orders/${order.order_id}`);
    } catch (err: any) {
      setError(err?.message ?? "Could not place order");
    } finally {
      setPlacing(false);
    }
  };

  return (
    <AppShell
      rightPanel={<CartPanel onReviewOrder={(p) => p && setPreview(p)} onError={(m) => setError(m)} />}
    >
      <div className="flex flex-col h-[calc(100vh-4rem)] max-w-3xl mx-auto px-4 lg:px-8 pt-6 pb-4">
        <div className="mb-4 flex items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-[#292524]">Genie AI</h1>
            <p className="text-sm text-[#78716C]">Your personal food-ordering assistant</p>
          </div>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value as "en-IN" | "hi-IN")}
            aria-label="Response language"
            className="rounded-xl border border-[#E7E5E4] bg-white px-3 py-1.5 text-xs font-medium text-[#292524]"
          >
            <option value="en-IN">English (en-IN)</option>
            <option value="hi-IN">Hindi / Hinglish (hi-IN)</option>
          </select>
        </div>

        {error && (
          <div className="mb-3 rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs text-[#DC2626]">
            {error}
          </div>
        )}

        <div className="flex-1 overflow-y-auto space-y-5 pr-1">
          {messages.length === 0 && (
            <div className="rounded-2xl bg-white border border-[#E7E5E4] p-6 space-y-3">
              <div className="flex items-center gap-2">
                <div className="h-8 w-8 rounded-full bg-[#F97316] flex items-center justify-center text-white">
                  <Sparkles className="h-4 w-4" />
                </div>
                <span className="font-bold text-[#292524]">Meet Genie</span>
              </div>
              <p className="text-sm text-[#78716C]">
                Tell me what you're craving, your budget, spice preference, or delivery time — I'll
                search live menus while enforcing your saved diet &amp; allergen rules.
              </p>
            </div>
          )}

          {messages.map((m) => (
            <div key={m.id} className="space-y-3">
              {m.role === "user" ? (
                <div className="flex justify-end">
                  <div className="max-w-md rounded-2xl bg-orange-50 border border-orange-100 px-4 py-3 text-sm text-[#292524]">
                    {m.content}
                  </div>
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <div className="h-7 w-7 rounded-full bg-[#F97316] flex items-center justify-center text-white">
                        <Sparkles className="h-3.5 w-3.5" />
                      </div>
                      <span className="text-sm font-bold text-[#292524]">Genie</span>
                    </div>
                    {tts.supported && m.content && (
                      <button
                        type="button"
                        onClick={() => tts.speak(m.id, m.content)}
                        className="p-1.5 rounded-lg text-[#78716C] hover:text-[#EA580C] hover:bg-orange-50 transition"
                        aria-label={tts.speakingId === m.id ? "Stop playback" : "Read message aloud"}
                      >
                        {tts.speakingId === m.id ? (
                          <VolumeX className="h-4 w-4 text-[#EA580C]" />
                        ) : (
                          <Volume2 className="h-4 w-4" />
                        )}
                      </button>
                    )}
                  </div>

                  {m.tool_trace && m.tool_trace.length > 0 && (
                    <div className="space-y-1.5">
                      {m.tool_trace.map((t, idx) => (
                        <div
                          key={idx}
                          className="rounded-xl bg-white border border-[#E7E5E4] px-3.5 py-2 flex items-center justify-between text-xs"
                        >
                          <span className="inline-flex items-center gap-1.5 font-medium text-[#16A34A]">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            {t.tool}
                          </span>
                          <span className="text-[#78716C]">
                            {t.status === "success" ? "Completed" : t.error_code ?? "Error"} ·{" "}
                            {t.duration_ms}ms
                          </span>
                        </div>
                      ))}
                    </div>
                  )}

                  {m.content && (
                    <div className="text-sm text-[#292524] whitespace-pre-wrap leading-relaxed">
                      {m.content}
                    </div>
                  )}

                  {m.recommendations && m.recommendations.length > 0 && (
                    <div className="space-y-2.5">
                      {m.recommendations.slice(0, 3).map((rec) => (
                        <div
                          key={`${rec.restaurant_id}-${rec.dish_id}`}
                          className="rounded-2xl bg-white border border-[#E7E5E4] p-4 flex items-center justify-between gap-4 shadow-sm"
                        >
                          <div className="flex items-center gap-3.5 min-w-0">
                            <div className="h-16 w-16 rounded-xl bg-orange-50 border border-orange-100 flex items-center justify-center shrink-0">
                              <Utensils className="h-6 w-6 text-[#F97316]" />
                            </div>
                            <div className="min-w-0">
                              <p className="text-sm font-bold text-[#292524] truncate">
                                {rec.dish_name}
                              </p>
                              <p className="text-xs text-[#78716C] truncate">{rec.restaurant_name}</p>
                              <p className="text-sm font-bold text-[#292524] mt-0.5">₹{rec.price_inr}</p>
                              <p className="text-xs text-[#16A34A]">
                                {rec.veg_type === "veg" ? "Vegetarian" : rec.veg_type} · {rec.eta_minutes} min
                              </p>
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => void sendMessage(`Add ${rec.dish_name} (${rec.dish_id}) to my cart`)}
                            className="inline-flex items-center gap-1 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white text-xs font-semibold px-4 py-2.5 transition shrink-0"
                          >
                            <Plus className="h-3.5 w-3.5" /> Add
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}

          {sending && (
            <div className="text-xs text-[#78716C] animate-pulse">Streaming from Genie...</div>
          )}
        </div>

        <div className="flex flex-wrap gap-2 py-3">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => void sendMessage(s)}
              className="rounded-full bg-orange-50/70 hover:bg-orange-100 border border-orange-200 px-3.5 py-1.5 text-xs font-medium text-[#EA580C] transition"
            >
              {s}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e: React.FormEvent) => {
            e.preventDefault();
            void sendMessage(input);
          }}
          className="relative flex items-center"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={speech.listening ? "Listening..." : "Ask Genie anything about food..."}
            className="w-full rounded-2xl bg-white border border-[#E7E5E4] pl-4 pr-24 py-3.5 text-sm text-[#292524] placeholder:text-[#78716C] focus:outline-none focus:ring-2 focus:ring-[#F97316]/30 focus:border-[#F97316] shadow-sm"
          />
          {speech.supported && (
            <button
              type="button"
              onClick={() => (speech.listening ? speech.stop() : speech.start((t) => setInput(t)))}
              className={`absolute right-12 rounded-xl p-2.5 transition ${
                speech.listening
                  ? "bg-red-50 text-[#DC2626] animate-pulse"
                  : "text-[#78716C] hover:text-[#EA580C] hover:bg-orange-50"
              }`}
              aria-label={speech.listening ? "Stop recording" : "Start voice input"}
              title={speech.listening ? "Stop recording" : "Voice input"}
            >
              {speech.listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            </button>
          )}
          {sending ? (
            <button
              type="button"
              onClick={stopGenerating}
              className="absolute right-2 rounded-xl bg-[#292524] hover:bg-black p-2.5 text-white transition"
              aria-label="Stop generating"
              title="Stop generating"
            >
              <Square className="h-4 w-4" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="absolute right-2 rounded-xl bg-[#F97316] hover:bg-[#EA580C] disabled:opacity-50 p-2.5 text-white transition"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          )}
        </form>
      </div>

      {preview && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 space-y-4 shadow-xl">
            <h2 className="text-lg font-bold text-[#292524]">Review your order</h2>
            <p className="text-xs text-[#78716C]">
              {preview.restaurant_name} · Delivery to {preview.delivery_address.address_line}
            </p>
            <div className="space-y-2 border-y border-[#E7E5E4] py-3">
              {preview.items.map((item) => (
                <div key={item.id} className="flex justify-between text-sm">
                  <span>
                    {item.quantity}x {item.dish_name}
                  </span>
                  <span className="font-semibold">₹{item.line_total_inr}</span>
                </div>
              ))}
            </div>
            <div className="flex justify-between text-sm font-bold">
              <span>Total (ETA {preview.delivery_eta_minutes} min)</span>
              <span>₹{preview.total_inr}</span>
            </div>
            <p className="text-[11px] text-[#78716C]">
              Simulated order — no real payment will be processed.
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setPreview(null)}
                className="flex-1 rounded-xl border border-[#E7E5E4] py-2.5 text-sm font-medium text-[#292524]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={placing}
                onClick={() => void handleConfirmPreview()}
                className="flex-1 rounded-xl bg-[#F97316] hover:bg-[#EA580C] text-white py-2.5 text-sm font-semibold"
              >
                {placing ? "Placing..." : "Confirm & place order"}
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
