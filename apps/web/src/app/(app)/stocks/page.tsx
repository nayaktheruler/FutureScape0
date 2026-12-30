"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bell, Search, Send, Star, Trash2, TrendingUp } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, Input, LoadingState, Select } from "@/components/ui/Primitives";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export default function StocksPage() {
  const qc = useQueryClient();
  const [query, setQuery] = useState("");
  const [selectedSymbol, setSelectedSymbol] = useState("RELIANCE");
  const [selectedEx, setSelectedEx] = useState("NSE");
  const [question, setQuestion] = useState("");
  const [assistantAns, setAssistantAns] = useState<string | null>(null);
  const [alertType, setAlertType] = useState("price_above");
  const [alertVal, setAlertVal] = useState("");

  const { data: provData, isLoading } = useQuery({ queryKey: ["stock-provider"], queryFn: () => apiFetch("/v1/stocks/provider-status") });
  const { data: searchData } = useQuery({ queryKey: ["stock-search", query], queryFn: () => apiFetch(`/v1/stocks/search?q=${encodeURIComponent(query)}`) });
  const { data: quoteData } = useQuery({ queryKey: ["stock-quote", selectedSymbol, selectedEx], queryFn: () => apiFetch(`/v1/stocks/quote/${encodeURIComponent(selectedSymbol)}?exchange=${selectedEx}`) });
  const { data: techData } = useQuery({ queryKey: ["stock-tech", selectedSymbol, selectedEx], queryFn: () => apiFetch(`/v1/stocks/technicals/${encodeURIComponent(selectedSymbol)}?exchange=${selectedEx}`) });
  const { data: watchData } = useQuery({ queryKey: ["stock-watch"], queryFn: () => apiFetch("/v1/stocks/watchlist") });
  const { data: alertData } = useQuery({ queryKey: ["stock-alerts"], queryFn: () => apiFetch("/v1/stocks/alerts") });

  const addWatch = useMutation({
    mutationFn: (it: any) => apiFetch("/v1/stocks/watchlist", { method: "POST", body: JSON.stringify({ symbol: it.symbol, exchange: it.exchange, name: it.name }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["stock-watch"] }),
  });
  const delWatch = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/stocks/watchlist/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["stock-watch"] }),
  });
  const addAlert = useMutation({
    mutationFn: () => apiFetch("/v1/stocks/alerts", { method: "POST", body: JSON.stringify({ symbol: selectedSymbol, exchange: selectedEx, alert_type: alertType, threshold_value: alertVal ? Number(alertVal) : null }) }),
    onSuccess: () => { setAlertVal(""); qc.invalidateQueries({ queryKey: ["stock-alerts"] }); },
  });
  const delAlert = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/stocks/alerts/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["stock-alerts"] }),
  });
  const askMut = useMutation({
    mutationFn: () => apiFetch("/v1/stocks/assistant", { method: "POST", body: JSON.stringify({ symbol: selectedSymbol, exchange: selectedEx, question }) }),
    onSuccess: (r) => { setAssistantAns(r.answer); setQuestion(""); },
  });

  if (isLoading) return <LoadingState label="Loading Stock Market Intelligence..." />;
  const providerOk = provData?.status === "Connected";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <TrendingUp className="h-6 w-6 text-cyan-400" /> Dynamic Stock Market Intelligence (India NSE / BSE)
          </h1>
          <p className="text-sm text-[#a5b4fc]/85">
            Provider-backed quotes, technical indicators, grounded AI research assistant, watchlists &amp; alerts. Educational research only.
          </p>
        </div>
        <Badge tone={providerOk ? "success" : "warning"}>
          Provider: {providerOk ? provData.active_provider : "Not Configured"}
        </Badge>
      </div>

      {!providerOk && (
        <Card className="p-4 border-amber-400/35 bg-amber-950/15 flex items-start gap-3 text-xs text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <div className="font-semibold">Real Market Data Provider Required (No Fake Prices Displayed)</div>
            <p>{provData?.licensing_note}</p>
          </div>
        </Card>
      )}

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Explorer */}
        <Card className="lg:col-span-4 p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Search className="h-4 w-4 text-pink-400" /> NSE / BSE Explorer
          </div>
          <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search ticker or sector (e.g. TCS, NIFTY)..." />
          <div className="max-h-80 overflow-y-auto space-y-1.5">
            {(searchData?.results || []).map((it: any) => (
              <div
                key={`${it.exchange}-${it.symbol}`}
                className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs cursor-pointer ${
                  selectedSymbol === it.symbol ? "border-cyan-400/50 bg-cyan-500/10" : "border-[#8b5cf6]/20 bg-[#0b091c]/70"
                }`}
                onClick={() => { setSelectedSymbol(it.symbol); setSelectedEx(it.exchange); }}
              >
                <div className="min-w-0">
                  <div className="font-mono font-semibold">{it.symbol} <span className="text-[#7c7aa8]">{it.exchange}</span></div>
                  <div className="text-[11px] text-[#a5b4fc] truncate">{it.name}</div>
                </div>
                <button
                  onClick={(e) => { e.stopPropagation(); addWatch.mutate(it); }}
                  title="Add to watchlist"
                  className="text-amber-300 hover:scale-110 transition-transform cursor-pointer p-1"
                >
                  <Star className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </Card>

        {/* Selected Instrument Quote & Technicals */}
        <Card className="lg:col-span-8 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold font-mono">{selectedSymbol} <span className="text-sm text-[#7c7aa8]">{selectedEx}</span></h2>
              <p className="text-xs text-[#a5b4fc]">Freshness: <span className="font-mono">{quoteData?.freshness || "unavailable"}</span></p>
            </div>
            <Badge tone={quoteData?.status === "ok" ? "success" : "warning"}>{quoteData?.status}</Badge>
          </div>

          {quoteData?.quote ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
              <div className="rounded-lg bg-[#0b091c]/80 border border-[#8b5cf6]/20 p-3"><span className="text-[#7c7aa8] block text-[10px]">PRICE</span><span className="text-lg font-bold text-cyan-300">{quoteData.quote.currency} {quoteData.quote.price}</span></div>
              <div className="rounded-lg bg-[#0b091c]/80 border border-[#8b5cf6]/20 p-3"><span className="text-[#7c7aa8] block text-[10px]">CHANGE %</span>{quoteData.quote.change_pct ?? "—"}%</div>
              <div className="rounded-lg bg-[#0b091c]/80 border border-[#8b5cf6]/20 p-3"><span className="text-[#7c7aa8] block text-[10px]">DAY H / L</span>{quoteData.quote.high ?? "—"} / {quoteData.quote.low ?? "—"}</div>
              <div className="rounded-lg bg-[#0b091c]/80 border border-[#8b5cf6]/20 p-3"><span className="text-[#7c7aa8] block text-[10px]">VOLUME</span>{quoteData.quote.volume ?? "—"}</div>
            </div>
          ) : (
            <div className="rounded-xl bg-[#0b091c]/75 border border-[#8b5cf6]/20 p-4 text-xs text-[#a5b4fc]">
              {quoteData?.message || "Live quote unavailable."}
            </div>
          )}

          {techData?.technicals?.series?.length > 0 ? (
            <div className="h-[240px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={techData.technicals.series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(139,92,246,0.16)" />
                  <XAxis dataKey="date" stroke="#7c7aa8" tick={{ fontSize: 10 }} />
                  <YAxis stroke="#7c7aa8" tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="close" name="Close" stroke="#22d3ee" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="sma_20" name="SMA 20" stroke="#ec4899" strokeWidth={1.6} dot={false} />
                  <Line type="monotone" dataKey="sma_50" name="SMA 50" stroke="#8b5cf6" strokeWidth={1.6} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="text-xs text-[#7c7aa8]">Historical OHLCV chart &amp; indicators (SMA, EMA, RSI, MACD, Bollinger Bands, Pivot S1/R1) render automatically once a licensed provider API key is configured.</div>
          )}

          {/* Grounded AI Stock Assistant */}
          <div className="pt-3 border-t border-[#8b5cf6]/20 space-y-2">
            <div className="text-xs font-semibold">AI Stock Research Assistant (Grounded • Educational Only)</div>
            <form onSubmit={(e) => { e.preventDefault(); if (question.trim()) askMut.mutate(); }} className="flex gap-2">
              <Input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={`Ask about ${selectedSymbol} price, volatility, or technicals...`} />
              <Button type="submit" size="sm" disabled={askMut.isPending}><Send className="h-3.5 w-3.5" /></Button>
            </form>
            {assistantAns && (
              <div className="rounded-xl bg-[#0b091c]/85 border border-[#8b5cf6]/25 p-3 text-xs whitespace-pre-wrap leading-relaxed">{assistantAns}</div>
            )}
          </div>
        </Card>
      </div>

      {/* Watchlist & Alerts */}
      <div className="grid md:grid-cols-2 gap-6">
        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold flex items-center gap-2"><Star className="h-4 w-4 text-amber-300" /> My Watchlist</h2>
          {(watchData?.items || []).length === 0 ? (
            <div className="text-xs text-[#7c7aa8]">Click the star icon in Explorer to track instruments.</div>
          ) : (
            <div className="space-y-1.5">
              {watchData.items.map((w: any) => (
                <div key={w.id} className="flex items-center justify-between rounded-lg bg-[#0b091c]/75 border border-[#8b5cf6]/20 px-3 py-2 text-xs">
                  <span className="font-mono">{w.symbol} ({w.exchange}) — {w.name}</span>
                  <button onClick={() => delWatch.mutate(w.id)} className="text-rose-400 cursor-pointer"><Trash2 className="h-3.5 w-3.5" /></button>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold flex items-center gap-2"><Bell className="h-4 w-4 text-pink-400" /> Price &amp; Event Alerts</h2>
          <form onSubmit={(e) => { e.preventDefault(); addAlert.mutate(); }} className="flex gap-2">
            <Select value={alertType} onChange={(e) => setAlertType(e.target.value)}>
              <option value="price_above">Price Above</option>
              <option value="price_below">Price Below</option>
              <option value="pct_move">% Move</option>
              <option value="announcement">Announcement</option>
            </Select>
            <Input type="number" step="any" value={alertVal} onChange={(e) => setAlertVal(e.target.value)} placeholder="Threshold" />
            <Button type="submit" size="sm">Add</Button>
          </form>
          <div className="space-y-1.5">
            {(alertData?.alerts || []).map((a: any) => (
              <div key={a.id} className="flex items-center justify-between rounded-lg bg-[#0b091c]/75 border border-[#8b5cf6]/20 px-3 py-2 text-xs">
                <span className="font-mono">{a.symbol} • {a.alert_type} {a.threshold_value ?? ""}</span>
                <button onClick={() => delAlert.mutate(a.id)} className="text-rose-400 cursor-pointer"><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
